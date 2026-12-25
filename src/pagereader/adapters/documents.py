import time
from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePosixPath
lazy from http.client import HTTPException
lazy from urllib.request import urlopen
lazy from zipfile import BadZipFile, ZipFile

from ..domain.errors import CannotContinue
from ..domain.pages import Document
from .page_streams import parquet_reader, unpack
from .turning import save_turned

ATTEMPTS = 4


def download(document: Document, folder: Path, pause: float = 1.0) -> None:
    """Put the document in the folder as name.pdf, unless the recorded one is already there.

    A table of scanned pages and a plain list keep their own ending. The pages of a table are unpacked.
    A zip file stands for the one PDF in it, and the recorded hash is the hash of that PDF.
    A document that was published on its side is turned, and the recorded one is kept beside it.
    """
    kind = PurePosixPath(document.url).suffix
    file = folder / f"{document.name}{kind if kind in ('.parquet', '.txt') else '.pdf'}"
    recorded = file.with_suffix(".as-published.pdf") if document.turns else file
    if file.exists() and recorded.exists() and _is_recorded(document, recorded.read_bytes()):
        return
    if kind == ".parquet":
        parquet_reader()  # a missing package is reported now, not after the whole download
    problem = ""
    for attempt in range(ATTEMPTS):
        time.sleep(pause * attempt)
        try:
            with urlopen(document.url, timeout=60) as reply:
                content = reply.read()
            if kind == ".zip":
                content = _only_pdf(content)
        except (OSError, HTTPException, BadZipFile) as error:
            problem = str(error)
            continue
        if _is_recorded(document, content):
            folder.mkdir(parents=True, exist_ok=True)
            if kind == ".parquet":
                unpack(content, folder)
            if document.turns:
                save_turned(content, document.turns, file)
            recorded.write_bytes(content)  # last, so a stopped run unpacks again
            return
        problem = f"the site sent {len(content)} bytes that are not the recorded one"
    raise CannotContinue(f"{document.name}: {problem} ({document.url})")


def _only_pdf(content: bytes) -> bytes:
    with ZipFile(BytesIO(content)) as packed:
        names = [name for name in packed.namelist() if name.lower().endswith(".pdf")]
        if len(names) != 1:
            raise BadZipFile(f"the zip file has {len(names)} PDFs, not one")
        return packed.read(names[0])


def _is_recorded(document: Document, content: bytes) -> bool:
    return sha256(content).hexdigest() == document.sha256
