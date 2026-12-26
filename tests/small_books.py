"""Small PDFs that are really drawn, and a stand-in for the model that knows what is on them."""

from collections.abc import Sequence
from contextlib import suppress
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from pagereader.adapters.pictures import Blank, draw
from pagereader.application.book_check import shown
from pagereader.application.new_book import scanned
from pagereader.domain.answers import Question
from pagereader.domain.questions import KIND, NUMBER, READABLE
from tests.stand_ins import StandIn, put_in_place


def scan_of(file: Path, *written: float) -> Path:
    """A PDF with lines of writing down to a share of each page. Every page has its own line height."""
    pages = []
    for number, share in enumerate(written, start=3):
        page = Image.new("RGB", (600, 400), "white")
        for top in range(10, round(400 * share), 6 * number):
            for word in range(40, 560, 40):  # unbroken lines would be the printed rules of empty paper
                ImageDraw.Draw(page).rectangle((word, top, word + 25, top + 3 * number), fill="black")
        pages.append(page)
    pages[0].save(file, "PDF", save_all=True, append_images=pages[1:])
    return file


def model(
    monkeypatch: pytest.MonkeyPatch, file: Path, printed: Sequence[int | None], patience: int = 1000
) -> StandIn:
    """Knows what each picture shows, because it drew the same ones. `printed` is the number on each page."""
    pages: dict[str, int] = {}
    for view in shown([scanned(file.stem, len(printed))]):
        with suppress(Blank):
            pages[draw(view.regions, file.parent).sha256] = view.regions[0].page

    def says(picture: str, question: Question) -> str:
        number = printed[pages[picture] - 1]
        return {NUMBER: str(number or "none"), READABLE: "Yes", KIND: "writing"}[question]

    return put_in_place(monkeypatch, StandIn(says, patience))
