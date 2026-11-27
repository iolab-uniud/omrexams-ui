import re
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from tinydb import TinyDB

TABLE = "scan_pages"
# Scans are ~600 dpi: a third of the resolution still decodes the QR codes.
QUICK_SCALE = 0.33
_write_lock = threading.Lock()


class StoreBlocked(Exception):
    """Raised by a write guard when the exam database must not be touched."""


def page_identity(path):
    identity, _, page = Path(path).stem.rpartition("-")
    if identity and page.isascii() and page.isdecimal():
        return identity, int(page)
    return None


def fingerprint(path):
    stat = Path(path).stat()
    return {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns}


def read_page_range(path):
    """Read the question range of a sorted page from its QR code."""
    import cv2
    from omrexams.utils import qrdecoder

    try:
        found = _quick_range(cv2, path)
        if found is not None:
            return found
        image = cv2.imread(str(path))
        if image is None:
            raise ValueError("Immagine della pagina non leggibile.")
        metadata = qrdecoder.decode(image)
        question_range = metadata.get("range")
        usable = question_range is not None and question_range != (0, 0) and None not in question_range
        return {"range": list(question_range) if usable else None, "error": None}
    except (AssertionError, RuntimeError, TypeError, ValueError, cv2.error) as error:
        return {"range": None, "error": str(error) or "Intervallo domande non disponibile."}


def _quick_range(cv2, path):
    try:
        import zxingcpp
    except ImportError:
        return None
    from omrexams.utils.qrdecoder import BOTTOM_RIGHT_REGEX

    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        return None
    small = cv2.resize(image, None, fx=QUICK_SCALE, fy=QUICK_SCALE, interpolation=cv2.INTER_AREA)
    for code in zxingcpp.read_barcodes(small):
        match = re.search(BOTTOM_RIGHT_REGEX, code.text)
        if match is None:
            continue
        start, end = match.group("start"), match.group("end")
        if start is None or end is None or int(start) == int(end) == 0:
            return {"range": None, "error": None}
        return {"range": [int(start), int(end)], "error": None}
    return None


def sorted_pages(sorted_dir):
    pages = {}
    for path in Path(sorted_dir).glob("*.png"):
        identity = page_identity(path)
        if identity and path.is_file():
            pages[identity] = path
    return pages


def load_rows(database):
    if not Path(database).is_file():
        return {}
    with TinyDB(database, access_mode="r") as db:
        if TABLE not in db.tables():
            return {}
        return {(row["student_id"], row["page"]): row for row in db.table(TABLE).all()}


def _is_fresh(row, path):
    return row is not None and (row["size"], row["mtime_ns"]) == tuple(fingerprint(path).values())


def stale_pages(database, sorted_dir, students=None):
    rows = load_rows(database)
    return [
        (key, path) for key, path in sorted(sorted_pages(sorted_dir).items())
        if (students is None or key[0] in students) and not _is_fresh(rows.get(key), path)
    ]


def refresh(database, sorted_dir, *, students=None, reader=None, progress=None, workers=4, guard=None):
    """Read missing or outdated page ranges and store them in the exam JSON.

    Returns the freshly read rows and whether they were persisted: `guard` is a
    context manager factory that may raise StoreBlocked to refuse the write.
    """
    reader = reader or read_page_range
    database = Path(database)
    pending = stale_pages(database, sorted_dir, students)
    results = []
    try:
        if progress:
            progress(0, len(pending), "Lettura dei QR delle pagine smistate")
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futures = {pool.submit(reader, path): (key, path) for key, path in pending}
            for done, future in enumerate(as_completed(futures), 1):
                key, path = futures[future]
                results.append({
                    "student_id": key[0], "page": key[1], **fingerprint(path), **future.result(),
                })
                if progress:
                    try:
                        progress(done, len(pending), "Lettura dei QR delle pagine smistate")
                    except BaseException:
                        for other in futures:
                            other.cancel()
                        raise
    finally:
        stored = _store(database, results, guard or nullcontext)
    return results, stored


def ensure_rows(database, sorted_dir, *, students=None, reader=None, guard=None):
    """Page rows for the requested students, reading what the cache lacks."""
    results, _ = refresh(database, sorted_dir, students=students, reader=reader, guard=guard)
    rows = load_rows(database)
    rows.update({(row["student_id"], row["page"]): row for row in results})
    return rows


def _store(database, results, guard):
    if not results:
        return True
    try:
        with _write_lock, guard(), TemporaryDirectory(prefix=".scan-pages-", dir=database.parent) as temporary:
            staged = Path(temporary) / database.name
            shutil.copy2(database, staged)
            with TinyDB(staged) as db:
                table = db.table(TABLE)
                merged = {(row["student_id"], row["page"]): row for row in table.all()}
                merged.update({(result["student_id"], result["page"]): result for result in results})
                # TinyDB rewrites the whole file on every operation: store in two writes.
                # Plain dicts, because Documents would keep their old ids and collide.
                table.truncate()
                table.insert_multiple([dict(row) for row in merged.values()])
            staged.replace(database)
    except StoreBlocked:
        return False
    return True
