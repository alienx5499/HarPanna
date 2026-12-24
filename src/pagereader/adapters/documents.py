import time
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path, PurePosixPath
from urllib.request import urlopen

from ..domain.errors import CannotContinue
from ..domain.pages import Document
from .page_streams import parquet_reader, unpack

ATTEMPTS = 4


def download(document: Document, folder: Path, pause: float = 1.0) -> None:
    """Put the document in the folder as name.pdf, unless the recorded one is already there.

    A table of scanned pages and a plain list keep their own ending. The pages of a table are unpacked.
    """
    kind = PurePosixPath(document.url).suffix
    file = folder / f"{document.name}{kind if kind in ('.parquet', '.txt') else '.pdf'}"
    if file.exists() and _is_recorded(document, file.read_bytes()):
        return
    if kind == ".parquet":
        parquet_reader()  # a missing package is reported now, not after the whole download
    problem = ""
    for attempt in range(ATTEMPTS):
        time.sleep(pause * attempt)
        try:
            with urlopen(document.url, timeout=60) as reply:
                content = reply.read()
        except (OSError, HTTPException) as error:
            problem = str(error)
            continue
        if _is_recorded(document, content):
            folder.mkdir(parents=True, exist_ok=True)
            if kind == ".parquet":
                unpack(content, folder)
            file.write_bytes(content)  # last, so a stopped run unpacks again
            return
        problem = f"the site sent {len(content)} bytes that are not the recorded one"
    raise CannotContinue(f"{document.name}: {problem} ({document.url})")


def _is_recorded(document: Document, content: bytes) -> bool:
    return sha256(content).hexdigest() == document.sha256
