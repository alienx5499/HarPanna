import time
from collections.abc import Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from hashlib import file_digest
from io import BufferedReader, BytesIO
from pathlib import Path, PurePosixPath
from threading import Lock
lazy from http.client import HTTPException
lazy from urllib.request import urlopen
lazy from zipfile import BadZipFile, ZipFile

from ..application.preparation import attempt_all
from ..domain.errors import CannotContinue
from ..domain.pages import Document
from .page_streams import parquet_reader, unpack
from .turning import save_turned

ATTEMPTS = 4
AT_ONCE = 4
"""Few enough to be polite to the site."""

_pdfium = Lock()
"""PDFium must not be used by two threads at once."""


def download_all(documents: Sequence[Document], folder: Path) -> None:
    """Try every document before giving up. Failures are told in the order of the list."""
    with ThreadPoolExecutor(AT_ONCE) as pool:
        running = [pool.submit(download, document, folder) for document in documents]
        try:
            attempt_all(running, Future.result)
        finally:
            pool.shutdown(cancel_futures=True)  # after Ctrl-C nothing new is started


def download(document: Document, folder: Path, pause: float = 1.0) -> None:
    """Put the document in the folder as name.pdf, unless the recorded one is already there.

    A table of scanned pages and a plain list keep their own ending. The pages of a table are unpacked.
    A zip file stands for the one PDF in it, and the recorded hash is the hash of that PDF.
    A document that was published on its side is turned, and the recorded one is kept beside it.
    """
    kind = PurePosixPath(document.url).suffix
    file = folder / f"{document.name}{kind if kind in ('.parquet', '.txt') else '.pdf'}"
    recorded = file.with_suffix(".as-published.pdf") if document.turns else file
    if file.exists() and recorded.exists():
        with recorded.open("rb") as kept:
            if _is_recorded(document, kept):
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
        if _is_recorded(document, BytesIO(content)):
            folder.mkdir(parents=True, exist_ok=True)
            with _pdfium:
                if kind == ".parquet":
                    unpack(content, folder)
                if document.turns:
                    save_turned(content, document.turns, file)
            recorded.write_bytes(content)  # last, so a stopped run unpacks again
            return
        problem = f"the site sent {len(content)} bytes, but it is not the recorded file"
    raise CannotContinue(f"{document.name}: {problem} ({document.url})")


def _only_pdf(content: bytes) -> bytes:
    with ZipFile(BytesIO(content)) as packed:
        names = [name for name in packed.namelist() if name.lower().endswith(".pdf")]
        if len(names) != 1:
            raise BadZipFile(f"the zip file has {len(names)} PDFs, not one")
        return packed.read(names[0])


def _is_recorded(document: Document, content: BufferedReader | BytesIO) -> bool:
    return file_digest(content, "sha256").hexdigest() == document.sha256
