from math import cos, radians, sin

import pytest
from PIL import Image, ImageDraw, ImageFilter

from pagereader.adapters.handwriting import measure
from pagereader.domain.handwriting import NOTHING, Hand, strangeness
from pagereader.domain.pages import PAGE_WIDTH


def page(slant: float, first: int = 0, rules: bool = True) -> Image.Image:
    """Lines of short strokes that lean by some degrees, on ruled paper."""
    image = Image.new("RGB", (PAGE_WIDTH, 900), (235, 232, 220))
    pen = ImageDraw.Draw(image)
    for row in range(160, 820, 60):
        if rules:
            pen.line((0, row + 12, PAGE_WIDTH, row + 12), fill=(120, 120, 120), width=2)
        for stroke in range(first, 40):
            x, tall = 100 + 25 * stroke, 14 + (stroke * 7 + row) % 15
            pen.line(
                (x, row, x + tall * sin(radians(slant)), row - tall * cos(radians(slant))),
                fill=(30, 30, 90),
                width=4,
            )
    return image


def stands_out(stranger: Image.Image) -> float:
    """How strange a page is in a book whose pages lean by 8 to 12 degrees."""
    book = [measure(page(8 + each % 5, first=each)) for each in range(8)]
    return strangeness([*book, measure(stranger)])[-1] or 0


def test_another_slant_stands_out_and_the_own_slant_does_not() -> None:
    assert stands_out(page(-25)) > 2
    assert stands_out(page(10)) < 1.5


@pytest.mark.parametrize("turn", [-6, 4])
def test_a_page_that_lies_askew_in_the_scanner_keeps_its_hand(turn: int) -> None:
    assert stands_out(page(10).rotate(turn, fillcolor=(235, 232, 220))) < 0.6 * stands_out(page(-25))


def test_paper_colour_and_a_softer_scan_make_little_difference() -> None:
    assert stands_out(page(10).convert("L").point(lambda grey: grey * 0.8).convert("RGB")) < 2
    assert stands_out(page(10).filter(ImageFilter.GaussianBlur(0.8))) < 2


def test_ruled_lines_are_not_writing() -> None:
    ruled, plain = (measure(page(10, rules=rules)) for rules in (True, False))
    assert ruled and plain
    assert ruled.ink == pytest.approx(plain.ink, rel=0.1)


def test_a_ruled_page_with_nothing_on_it_is_empty_and_a_blurred_one_may_not_be() -> None:
    unused = page(10, first=40)
    assert measure(unused) == NOTHING
    blurred = measure(unused.filter(ImageFilter.GaussianBlur(12)))
    assert blurred is None or not blurred.empty


def test_plain_paper_has_no_hand() -> None:
    assert measure(Image.new("RGB", (PAGE_WIDTH, 900), "white")) is None


def test_the_same_page_gives_the_same_hand() -> None:
    first = measure(page(10))
    assert isinstance(first, Hand)
    assert first == measure(page(10))
