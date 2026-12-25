import time
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path, PurePosixPath
from urllib.request import urlopen

from ..domain.errors import CannotContinue
from ..domain.pages import Document
from .page_streams import parquet_reader, unpack
from .turning import save_turned

ATTEMPTS = 4


def download(document: Document, folder: Path, pause: float = 1.0) -> None:
    """Put the document in the folder as name.pdf, unless the recorded one is already there.

    A table of scanned pages and a plain list keep their own ending. The pages of a table are unpacked.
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
        except (OSError, HTTPException) as error:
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


def _is_recorded(document: Document, content: bytes) -> bool:
    return sha256(content).hexdigest() == document.sha256
