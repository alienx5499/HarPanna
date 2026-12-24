from pathlib import Path

import pytest
from PIL import Image, ImageDraw


@pytest.fixture
def documents(tmp_path: Path) -> Path:
    """A folder with book.pdf: page 1 has a black bar at the top, page 2 is empty white paper."""
    marked, empty = (Image.new("RGB", (600, 400), "white") for _ in range(2))
    ImageDraw.Draw(marked).rectangle((0, 0, 600, 40), fill="black")
    folder = tmp_path / "documents"
    folder.mkdir()
    marked.save(folder / "book.pdf", save_all=True, append_images=[empty])
    return folder
