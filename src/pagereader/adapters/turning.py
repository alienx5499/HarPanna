"""Books that were published with every page lying on its side."""

from collections.abc import Sequence
from pathlib import Path

lazy import pypdfium2

from ..domain.errors import CannotContinue


def save_turned(content: bytes, turns: Sequence[int], file: Path) -> None:
    """Save the PDF with each page turned by its number of degrees, clockwise."""
    with pypdfium2.PdfDocument(content) as document:
        if len(turns) != len(document):
            raise CannotContinue(f"{file.name} has {len(document)} pages, but {len(turns)} turns are listed.")
        for page, turn in zip(document, turns, strict=True):
            page.set_rotation((page.get_rotation() + turn) % 360)
        document.save(file)
