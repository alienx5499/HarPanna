import json
from pathlib import Path

import pytest

from pagereader.adapters.masking import load_masks, masked_page
from pagereader.domain.books import Sheet
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Damage

MASKS = Path(__file__).parents[2] / "data" / "books-2018" / "masks.json"


@pytest.mark.parametrize(
    ("damage", "covered", "bare"), [(None, (100, 40), (900, 40)), (Damage.TURNED, (1100, 760), (300, 760))]
)
def test_a_box_covers_the_writing_and_turns_with_the_page(
    documents: Path, damage: Damage | None, covered: tuple[int, int], bare: tuple[int, int]
) -> None:
    page = masked_page(Sheet("book", 1, damage), documents, {"book": {1: [(0, 0, 0.5, 0.2)]}})
    grey = page.getpixel(covered)
    assert isinstance(grey, tuple) and min(grey) > 150
    dark = page.getpixel(bare)
    assert isinstance(dark, tuple) and max(dark) < 20


def test_covering_a_box_does_not_change_the_page_that_is_remembered(documents: Path) -> None:
    masked_page(Sheet("book", 1), documents, {"book": {1: [(0, 0, 1, 1)]}})
    dark = masked_page(Sheet("book", 1), documents, None).getpixel((100, 40))
    assert isinstance(dark, tuple) and max(dark) < 20


def test_a_page_without_boxes_is_left_alone(documents: Path) -> None:
    page = masked_page(Sheet("book", 1), documents, {"book": {2: [(0, 0, 1, 1)]}})
    dark = page.getpixel((100, 40))
    assert isinstance(dark, tuple) and max(dark) < 20


def test_a_book_nobody_looked_at_is_refused(documents: Path) -> None:
    with pytest.raises(CannotContinue, match="Nobody has looked for names in book"):
        masked_page(Sheet("book", 1), documents, {})


def test_a_new_book_without_any_masks_is_shown_as_it_is(documents: Path) -> None:
    dark = masked_page(Sheet("book", 1), documents, None).getpixel((100, 40))
    assert isinstance(dark, tuple) and max(dark) < 20


def test_an_empty_page_is_shown_too(documents: Path) -> None:
    assert masked_page(Sheet("book", 2), documents, None).getpixel((100, 40)) == (255, 255, 255)


@pytest.mark.parametrize("box", [[0.5, 0, 0.2, 1], [0, 0, 1, 1.2], [0, 0, 1]])
def test_a_wrong_box_is_refused_with_its_page(tmp_path: Path, box: list[float]) -> None:
    file = tmp_path / "masks.json"
    file.write_text(json.dumps({"book": {"7": [box]}}))
    with pytest.raises(CannotContinue, match="book, page 7"):
        load_masks(file)


def test_the_recorded_masks_cover_the_sixteen_books() -> None:
    masks = load_masks(MASKS)
    assert len(masks) == 16
    assert masks["12-029_geography"][12]
    # Every cover of an extra booklet has a box for the roll number.
    assert all(
        masks[book][page]
        for book, page in [
            ("10-086_science", 32),
            ("10-087_social-science", 32),
            ("12-027_history", 32),
            ("12-054_business_studies", 32),
            ("12-054_business_studies", 40),
        ]
    )
