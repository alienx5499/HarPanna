import time
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
from urllib.request import urlopen

from ..domain.errors import CannotContinue
from ..domain.pages import Document

ATTEMPTS = 4


def download(document: Document, folder: Path, pause: float = 1.0) -> None:
    """Put the document in the folder as name.pdf, unless the recorded one is already there."""
    file = folder / f"{document.name}.pdf"
    if file.exists() and _is_recorded(document, file.read_bytes()):
        return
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
            file.write_bytes(content)
            return
        problem = f"the site sent {len(content)} bytes that are not the recorded one"
    raise CannotContinue(f"{document.name}: {problem} ({document.url})")


def _is_recorded(document: Document, content: bytes) -> bool:
    return sha256(content).hexdigest() == document.sha256
