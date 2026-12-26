from math import dist, sqrt
from statistics import fmean, median

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pagereader.domain.books import ANOTHER_HAND
from pagereader.domain.errors import CannotContinue
from pagereader.domain.handwriting import FEWEST, LITTLE_INK, NOTHING, TRAITS, Hand, strangeness


def hand(trait: int, ink: int = 50_000, spread: int = 0) -> Hand:
    """A hand with one strong trait, and a little of another one so that no two pages are equal."""
    traits = [0] * TRAITS
    traits[trait], traits[-1 - spread] = 200, 20
    return Hand(bytes(traits).hex(), ink)


BOOK = [hand(0, spread=page) for page in range(8)]


def test_a_page_in_another_hand_stands_out() -> None:
    told = strangeness([*BOOK[:4], hand(5), *BOOK[4:]])
    assert all(each is not None for each in told)
    stranger, own = told[4] or 0, [each or 0 for place, each in enumerate(told) if place != 4]
    assert stranger > 2 > max(own)
    assert sorted(own)[len(own) // 2] == pytest.approx(1, abs=0.1)


def test_both_sides_of_a_strangers_sheet_stand_out() -> None:
    told = strangeness([*BOOK, hand(5), hand(5, spread=1)])
    assert min(each or 0 for each in told[-2:]) > ANOTHER_HAND


def test_a_few_pages_of_another_kind_are_no_stranger() -> None:
    drawings = [hand(5, spread=page) for page in range(4)]
    assert max(each or 0 for each in strangeness([*BOOK, *drawings])) < ANOTHER_HAND


def test_a_page_with_little_ink_needs_a_bigger_difference() -> None:
    full, few = (strangeness([*BOOK, hand(5, ink)])[-1] or 0 for ink in (50_000, 5_000))
    assert few < full


@pytest.mark.parametrize("left_out", [None, NOTHING, hand(5, LITTLE_INK - 1)])
def test_a_page_without_handwriting_is_left_out(left_out: Hand | None) -> None:
    with_empty = strangeness([*BOOK[:3], left_out, *BOOK[3:]])
    assert with_empty[3] is None
    assert [each for each in with_empty if each is not None] == strangeness(BOOK)


def test_a_few_pages_do_not_show_what_is_usual() -> None:
    assert strangeness(BOOK[: FEWEST - 1]) == [None] * (FEWEST - 1)
    assert None not in strangeness(BOOK[:FEWEST])
    assert strangeness([]) == []


def test_equal_pages_are_not_strange() -> None:
    assert strangeness([hand(0)] * 8) == [None] * 8


@given(st.lists(st.binary(min_size=TRAITS, max_size=TRAITS), min_size=FEWEST, max_size=12, unique=True))
def test_each_page_is_measured_against_the_second_and_third_most_like_it(pages: list[bytes]) -> None:
    inks = [LITTLE_INK + 1_000 * place for place in range(len(pages))]
    far = [
        fmean(sorted(dist(own, other) for other in pages)[2:4]) * sqrt(ink / median(inks))
        for own, ink in zip(pages, inks, strict=True)
    ]
    told = strangeness([Hand(own.hex(), ink) for own, ink in zip(pages, inks, strict=True)])
    assert told == [each / median(far) for each in far]


def test_a_hand_of_another_size_is_refused() -> None:
    with pytest.raises(CannotContinue, match="Pin it again"):
        strangeness([*BOOK, Hand("0f", 50_000)])
