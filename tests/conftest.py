from collections.abc import Callable
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from pagereader.application.book_check import shown
from pagereader.domain.books import Scan
from pagereader.domain.pages import LOOK_HEIGHT, LOOK_WIDTH, Pin, picture_key

type PinsOf = Callable[..., dict[str, Pin]]


@pytest.fixture
def documents(tmp_path: Path) -> Path:
    """A folder with book.pdf: page 1 has a black bar at the top, page 2 is empty white paper."""
    marked, empty = (Image.new("RGB", (600, 400), "white") for _ in range(2))
    ImageDraw.Draw(marked).rectangle((0, 0, 600, 40), fill="black")
    folder = tmp_path / "documents"
    folder.mkdir()
    marked.save(folder / "book.pdf", save_all=True, append_images=[empty])
    return folder


@pytest.fixture
def pins_of() -> PinsOf:
    """Pins the pictures of some scans. Each is named by what it shows, so a stand-in can read the name."""

    def pins(*scans: Scan) -> dict[str, Pin]:
        views = {picture_key(view.regions): view for view in shown(scans)}
        return {key: Pin(key.replace("/", "_"), _look(view.regions[-1].page)) for key, view in views.items()}

    return pins


def _look(page: int) -> str:
    """Pages differ in how far apart their lines are."""
    return "".join(("1" if row % (page + 3) == 0 else "e") * LOOK_WIDTH for row in range(LOOK_HEIGHT))
