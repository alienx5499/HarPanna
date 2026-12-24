"""One PDF from a school's scanner."""

from hashlib import sha256
from pathlib import Path

from ..domain.errors import CannotContinue
from .pictures import open_pdf


def take_in(file: Path, books: Path) -> tuple[Path, int]:
    """Copies the PDF into a folder of its own among the books. Gives that folder and the number of pages.

    The content is part of the folder's name: a check that was stopped finds its answers again, and another
    scan under the same file name never mixes with them.
    """
    if not file.is_file():
        raise CannotContinue(f"{file} is not a file on this computer.")
    with open_pdf(file) as document:
        pages = len(document)
    content = file.read_bytes()
    folder = books / f"{file.stem}-{sha256(content).hexdigest()[:8]}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{file.stem}.pdf").write_bytes(content)
    return folder, pages
