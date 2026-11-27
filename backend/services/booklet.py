import math
import os
import re
import stat
import tempfile

from omrexams.generate import A3SIZE, make_book
from omrexams.qr_validation import _signature, decode_page_qrs
from omrexams.utils.qrdecoder import BOTTOM_RIGHT_REGEX
from pypdf import PdfReader, PdfWriter, Transformation
from pypdf._page import PageObject


def _decode_page(page, page_number):
    identity, geometry = decode_page_qrs(page, page_number)
    return identity, int(re.fullmatch(BOTTOM_RIGHT_REGEX, geometry).group("page"))


def _booklet_groups(reader, progress):
    groups = []
    current = []
    student_id = None
    has_padding = False
    total = len(reader.pages)
    if not total:
        raise ValueError("Il PDF non contiene pagine.")
    for index, page in enumerate(reader.pages):
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        if abs(width - 595.28) > 3 or abs(height - 841.89) > 3 or page.rotation % 360:
            raise ValueError(f"La pagina {index + 1} non è un A4 verticale non ruotato.")
        if page.get_contents() is None:
            if not current or has_padding or len(current) % 2 == 0:
                raise ValueError(f"Pagina vuota inattesa alla posizione {index + 1}.")
            has_padding = True
        else:
            identity, number = _decode_page(page, index + 1)
            if number == 1:
                if current:
                    groups.append((current, has_padding))
                current = [page]
                student_id = identity
                has_padding = False
            elif not current or has_padding or identity != student_id or number != len(current) + 1:
                raise ValueError(f"Sequenza dei compiti non valida alla pagina {index + 1}.")
            else:
                current.append(page)
        progress(index + 1, total, "Analisi dei QR e separazione dei compiti")
    if current:
        groups.append((current, has_padding))
    if not groups:
        raise ValueError("Il PDF non contiene compiti riconoscibili.")
    return groups


def _add_booklet(writer, pages):
    length = math.ceil(len(pages) / 4) * 4
    booklet = next(make_book(range(1, len(pages) + 1), length))
    for index in range(0, len(booklet), 2):
        sheet = PageObject.create_blank_page(**A3SIZE)
        for side, page_number in enumerate(booklet[index:index + 2]):
            if page_number is not None:
                sheet.merge_transformed_page(
                    pages[page_number - 1],
                    Transformation().translate(side * A3SIZE["width"] / 2, 0),
                    expand=False,
                )
        writer.add_page(sheet)


def _distribution_chunks(count, half_row):
    """Split each row into numbered half-row stacks."""
    chunks = []
    for start in range(0, count, 2 * half_row):
        block = list(range(start, min(start + 2 * half_row, count)))
        first, second = block[:half_row][::-1], block[half_row:][::-1]
        for chunk in (first, second):
            if chunk:
                chunks.append(chunk)
    return chunks


def _convert_source(source_path, progress, build_writers, candidate_names):
    directory = os.path.dirname(source_path)
    temp_paths = []
    try:
        fd = os.open(source_path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as source:
            initial = _signature(os.fstat(source.fileno()))
            reader = PdfReader(source)
            if reader.is_encrypted:
                raise ValueError("Il PDF è protetto da password e non può essere convertito.")
            groups = _booklet_groups(reader, progress)
            writers = build_writers(groups, progress)
            mode = stat.S_IMODE(os.fstat(source.fileno()).st_mode)
            for index, writer in enumerate(writers):
                with tempfile.NamedTemporaryFile(dir=directory, prefix=".omrexams-booklet-", delete=False) as temp:
                    temp_paths.append(temp.name)
                    os.fchmod(temp.fileno(), mode)
                    writer.write(temp)
                progress(index + 1, len(writers), "Scrittura dei file PDF")
            if _signature(os.fstat(source.fileno())) != initial or _signature(os.stat(source_path, follow_symlinks=False)) != initial:
                raise ValueError("Il PDF originale è cambiato durante la conversione.")
            variant = 1
            while True:
                progress(len(writers), len(writers), "Pubblicazione dei file PDF")
                names = candidate_names(len(writers), variant)
                linked = []
                try:
                    for temp_path, name in zip(temp_paths, names):
                        os.link(temp_path, os.path.join(directory, name))
                        linked.append(name)
                    return names
                except FileExistsError:
                    for name in linked:
                        os.unlink(os.path.join(directory, name))
                    variant += 1
    finally:
        for temp_path in temp_paths:
            if os.path.exists(temp_path):
                os.unlink(temp_path)


def create_booklet(source_path, progress):
    stem = os.path.splitext(os.path.basename(source_path))[0]

    def build(groups, progress):
        writer = PdfWriter()
        for index, (pages, _) in enumerate(groups):
            _add_booklet(writer, pages)
            progress(index + 1, len(groups), "Preparazione dei libretti A3")
        return [writer]

    def names(count, variant):
        return [f"{stem}-libretto-A3{'-' + str(variant) if variant > 1 else ''}.pdf"]

    return _convert_source(source_path, progress, build, names)[0]


def create_distribution(source_path, half_row, paper, progress):
    if half_row < 1:
        raise ValueError("La numerosità per mezza fila deve essere almeno 1.")
    if paper not in ("A3", "A4"):
        raise ValueError("Formato di uscita non valido: usare A3 o A4.")
    stem = os.path.splitext(os.path.basename(source_path))[0]

    def build(groups, progress):
        chunks = _distribution_chunks(len(groups), half_row)
        writers = []
        for index, chunk in enumerate(chunks):
            writer = PdfWriter()
            for group_index in chunk:
                pages, padded = groups[group_index]
                if paper == "A3":
                    _add_booklet(writer, pages)
                else:
                    for page in pages:
                        writer.add_page(page)
                    if padded:
                        writer.add_page(PageObject.create_blank_page(
                            width=float(pages[0].mediabox.width),
                            height=float(pages[0].mediabox.height),
                        ))
            writers.append(writer)
            progress(index + 1, len(chunks), f"Preparazione delle mazzette {paper} per la consegna")
        return writers

    def names(count, variant):
        digits = max(2, len(str(count)))
        suffix = f"-v{variant}" if variant > 1 else ""
        return [
            f"{index:0{digits}d}-{stem}-consegna{half_row}-{paper}{suffix}.pdf"
            for index in range(1, count + 1)
        ]

    return _convert_source(source_path, progress, build, names)
