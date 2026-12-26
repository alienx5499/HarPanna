from hashlib import sha256
from math import cos, dist, radians, sin

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from pagereader.adapters.handwriting import DIRECTIONS, PAIRS, WIDTHS, measure, turns
from pagereader.domain.handwriting import LITTLE_INK, NOTHING, Hand, strangeness
from pagereader.domain.pages import LOOK_HEIGHT, LOOK_WIDTH, PAGE_WIDTH, likeness


def page(slant: float, first: int = 0, rules: bool = True, width: int = 4) -> Image.Image:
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
                width=width,
            )
    return image


def stands_out(stranger: Image.Image) -> float:
    """How strange a page is in a book whose pages lean by 8 to 12 degrees."""
    book = [page(8 + each % 5, first=each) for each in range(8)]
    return strangeness([measure(each)[1] for each in [*book, stranger]])[-1] or 0


def moved(changed: Image.Image) -> float:
    """How far the traits of a changed page are from its own, where 1 is as far as a page in another slant."""
    own, now, other = (measure(each)[1] for each in (page(10), changed, page(-25)))
    assert own and now and other
    return dist(*map(bytes.fromhex, (own.traits, now.traits))) / dist(
        *map(bytes.fromhex, (own.traits, other.traits))
    )


def test_another_slant_stands_out_and_the_own_slant_does_not() -> None:
    assert stands_out(page(-25)) > 2
    assert stands_out(page(10)) < 1.5


@pytest.mark.parametrize("width", [2, 6])
def test_a_finer_or_thicker_pen_stands_out_though_it_leans_like_the_book(width: int) -> None:
    assert stands_out(page(10, width=width)) > 2.5


@pytest.mark.parametrize("turn", [-6, 4])
def test_a_page_that_lies_askew_in_the_scanner_keeps_its_hand(turn: int) -> None:
    assert moved(page(10).rotate(turn, fillcolor=(235, 232, 220))) < 0.7


def test_darker_paper_makes_no_difference_and_a_softer_scan_little() -> None:
    assert moved(page(10).convert("L").point(lambda grey: grey * 0.8).convert("RGB")) < 0.05
    assert moved(page(10).filter(ImageFilter.GaussianBlur(0.8))) < 0.65


def test_ruled_lines_are_not_writing() -> None:
    ruled, plain = (measure(page(10, rules=rules))[1] for rules in (True, False))
    assert ruled and plain
    assert ruled.ink == pytest.approx(plain.ink, rel=0.1)


@pytest.mark.parametrize("blur", [0, 12])
@pytest.mark.parametrize("rules", [True, False])
def test_paper_with_nothing_on_it_is_empty_however_it_was_scanned(rules: bool, blur: int) -> None:
    unused = page(10, first=40, rules=rules).filter(ImageFilter.GaussianBlur(blur))
    assert measure(unused) == ("", NOTHING)


def bent_rules() -> Image.Image:
    """Empty paper that did not lie flat, so its printed lines bend."""
    image = Image.new("RGB", (PAGE_WIDTH, 900), (235, 232, 220))
    pen = ImageDraw.Draw(image)
    for row in range(160, 820, 60):
        pen.line([(x, row + 12 * sin(x / 90)) for x in range(0, PAGE_WIDTH + 1, 10)], (120, 120, 120), 2)
    return image


def test_bent_rules_count_as_ink_and_still_leave_the_paper_unmarked() -> None:
    hand = measure(bent_rules())[1]
    assert hand and hand.ink >= LITTLE_INK and hand.unmarked


def test_writing_marks_the_paper_also_when_most_of_the_page_is_blurred() -> None:
    written = page(10)
    soft = written.filter(ImageFilter.GaussianBlur(12))
    soft.paste(written.crop((0, 700, PAGE_WIDTH, 900)), (0, 700))
    for one in (written, soft):
        hand = measure(one)[1]
        assert hand and not hand.unmarked


def test_blurred_writing_is_not_empty_paper_and_looks_like_no_other_page() -> None:
    look, hand = measure(page(10).filter(ImageFilter.GaussianBlur(12)))
    assert look == ""
    assert hand is None or not hand.empty


def test_the_same_page_gives_the_same_hand() -> None:
    first = measure(page(10))
    assert isinstance(first[1], Hand)
    assert first == measure(page(10))


def written(lines: int, shift: int = 0) -> Image.Image:
    """A page with a stamp, a dark scanner edge and printed rules, and some lines that end unevenly."""
    image = Image.new("RGB", (PAGE_WIDTH, 1600), (235, 232, 220))
    pen = ImageDraw.Draw(image)
    pen.rectangle((0, 0, 25, 1600), fill="black")
    pen.rectangle((900, 20, 1150, 150), fill=(60, 60, 60))
    for row in range(24):
        pen.line((0, 240 + 55 * row, PAGE_WIDTH, 240 + 55 * row), fill=(120, 120, 120), width=2)
    for row in range(lines):
        for word in range(4 + (row * lines) % 7):
            x, y = 90 + shift + 140 * word, 200 + shift + 55 * row
            pen.text((x, y), "word", fill=(30, 30, 90), font_size=44)
    return image


def test_a_page_scanned_again_looks_the_same_and_another_page_of_the_book_does_not() -> None:
    first, again, other = (measure(each)[0] for each in (written(20), written(20, shift=6), written(11)))
    assert len(first) == LOOK_WIDTH * LOOK_HEIGHT
    assert likeness(first, again) > 0.95
    assert likeness(first, other) < 0.8


def test_a_look_that_is_made_in_another_way_must_be_pinned_again() -> None:
    # `fetch` keeps the pins of pictures it has. If this fails, run `fetch --renew` on every set of scans.
    assert sha256(measure(written(20))[0].encode()).hexdigest()[:16] == "eff1bc909a9d7411"


@pytest.mark.parametrize("wide", [4, 9, 30])
def test_the_width_of_a_stroke_is_measured_behind_its_edge(wide: int) -> None:
    ink = np.zeros((300, 200), bool)
    ink[50:250, 100 : 100 + wide] = True
    widths = turns(ink)[0][PAIRS:].reshape(DIRECTIONS, WIDTHS)
    across = widths[[0, DIRECTIONS // 2]].sum(axis=0)  # the two long sides
    # The blur puts the edge a pixel or so to either side, and more than the last step is not told apart.
    assert abs(int(across.argmax()) - min(wide, WIDTHS - 1)) <= 1
    assert np.square(widths).sum() == pytest.approx(1)
