"""One PDF from a school's scanner."""

from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
lazy import fcntl

from ..domain.errors import CannotContinue
from .pictures import open_pdf

SHORT = 60
"""Letters of the file's name in the name of the folder. The page with the result is named after the folder,
and a file system takes 255 bytes, of which a Hindi letter needs three."""


def take_in(file: Path, books: Path) -> tuple[Path, int]:
    """Copies the PDF into a folder of its own among the books. Gives that folder and the number of pages.

    The content is part of the folder's name: a check that was stopped finds its answers again, and another
    scan under the same file name never mixes with them.
    """
    if not file.is_file():
        raise CannotContinue(f"{file} is not a file on this computer.")
    content = file.read_bytes()  # first, because PDFium calls a file it may not read damaged
    with open_pdf(file) as document:
        pages = len(document)
    folder = books / f"{file.stem[:SHORT]}-{sha256(content).hexdigest()[:8]}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{file.stem}.pdf").write_bytes(content)
    return folder, pages


@contextmanager
def alone(folder: Path) -> Iterator[None]:
    """One check of a book at a time. Two would record the same answers, and such a file is refused later."""
    with (folder / "lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise CannotContinue(
                "This book is being checked in another window. Wait for it or stop it there."
            ) from None
        yield
