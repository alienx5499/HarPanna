"""The folder for everything that must not go into the repository: documents, pictures, models and screens."""

from collections.abc import Sequence
from pathlib import Path

from ..adapters.pictures import Blank, PictureFolder, draw
from ..domain.pages import Picture, Region

LOCAL = Path("local")
DOCUMENTS = LOCAL / "documents"
PICTURES = PictureFolder(LOCAL / "pictures")


def draw_unless_empty(regions: Sequence[Region], documents: Path) -> Picture | None:
    """None where the paper is empty, as some pages of a real book are."""
    try:
        return draw(regions, documents)
    except Blank:
        return None


def write_screen(name: str, html: str) -> None:
    # Only the last part of the name, so no page picture can end up outside the local folder.
    file = LOCAL / f"{Path(name).name}.html"
    file.parent.mkdir(exist_ok=True)
    file.write_text(html, encoding="utf-8")
    print(file)
