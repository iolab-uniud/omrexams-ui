import json
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from pypdf import PdfReader, PdfWriter

from omrexams.sort import Sort


def archive_pages(work_dir, task_id, discarded_pages, check_cancelled):
    if not discarded_pages:
        return
    work_dir = Path(work_dir)
    scans = (work_dir / "scans").resolve()
    archive = work_dir / "inspection"
    if archive.is_symlink():
        raise ValueError("La cartella di ispezione non può essere un collegamento simbolico.")
    archive.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix=".staging-", dir=archive) as temporary:
        batch = Path(temporary) / "batch"
        batch.mkdir()
        entries = []
        discarded = sorted(
            discarded_pages,
            key=lambda page: (page["filename"], page["page"], page.get("half") == 1),
        )
        for filename, pages in groupby(discarded, key=lambda page: page["filename"]):
            source = (scans / Path(filename).name).resolve(strict=True)
            if source.parent != scans:
                raise ValueError("Il PDF da ispezionare non appartiene alla cartella delle scansioni.")
            with source.open("rb") as stream:
                reader = PdfReader(stream)
                for page in pages:
                    check_cancelled()
                    index = page["page"]
                    half = page.get("half")
                    document = reader.pages[index]
                    if half is not None:
                        document = Sort.split_page(document)[half]
                    writer = PdfWriter()
                    writer.add_page(document)
                    number = len(entries) + 1
                    writer.write(batch / f"{number}.pdf")
                    entries.append({
                        "batch": task_id, "number": number, "filename": source.name,
                        "page": index + 1, "half": half,
                    })
        (batch / "pages.json").write_text(json.dumps(entries), encoding="utf-8")
        check_cancelled()
        batch.rename(archive / task_id)


def list_inspection_pages(work_dir):
    manifests = sorted(
        (Path(work_dir) / "inspection").glob("*/pages.json"),
        key=lambda path: path.stat().st_mtime_ns,
        reverse=True,
    )
    return [
        page for path in manifests
        if not path.parent.is_symlink() and not path.is_symlink()
        for page in json.loads(path.read_text(encoding="utf-8"))
        if not page.get("assigned")
    ]
