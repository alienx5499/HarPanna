"""Books as they were really read: numbers misread or not seen, covers, graph sheets and extra booklets."""

from itertools import combinations
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pagereader.domain import page_order
from pagereader.domain.books import Fault, Finding, Reading
from pagereader.domain.checks import check
from pagereader.domain.page_numbers import ODD, explained, numbered

WRITTEN: dict[str, Any] = {"readable": True, "strangeness": 1.0}
COVER: dict[str, Any] = {"readable": True, "strangeness": 3.0}
STRANGE: dict[str, Any] = {"readable": True, "strangeness": 3.0}
BLANK: dict[str, Any] = {"readable": None, "strangeness": None}
PLAIN: dict[str, Any] = {"readable": False, "strangeness": 3.0, "sharp": True, "no_answer": True}
MAP: dict[str, Any] = {**PLAIN, "is_map": True}
GRAPH: dict[str, Any] = {**PLAIN, "is_graph": True}


def found(numbers: list[int | None], **places: dict[str, Any]) -> list[tuple[list[int], Fault]]:
    """Written pages with these numbers. `p3=MAP` puts something else at place 3."""
    findings = check(
        [
            Reading(place, number, **places.get(f"p{place}", WRITTEN))
            for place, number in enumerate(numbers, start=1)
        ]
    )
    return [_short(finding) for finding in findings]


def _short(finding: Finding) -> tuple[list[int], Fault]:
    return list(finding.places), finding.fault


def test_a_graph_sheet_does_not_hide_a_lost_page() -> None:
    # Four sides of graph paper are pages 5 to 8. The next number is 10, so page 9 is gone.
    assert found([3, 4, None, None, None, None, 10, 11]) == [([3, 4, 5, 6, 7], Fault.MISSING)]
    assert found([3, 4, None, 9, 10]) == []


@pytest.mark.parametrize(
    ("numbers", "graphs", "places"),
    [
        pytest.param([3, 4, None, None, 9, 10], [3, 4], None, id="both sides"),
        pytest.param([3, 4, None, None, 9, 10], [4], None, id="one side was taken for writing"),
        pytest.param([3, 4, None, None, None, 10], [4, 5], None, id="both sides beside an unread page"),
        pytest.param([3, 4, None, None, None, None, 9], [3, 5], None, id="both sides and their empty backs"),
        pytest.param([3, 4, None, None, 13, 14], [3, 4], None, id="one side each of two sheets"),
        pytest.param([3, 4, None, None, 9, 10], [], [3, 4, 5], id="no graph was seen"),
        pytest.param([3, 4, None, None, 10, 11], [3, 4], [3, 4, 5], id="both sides and a lost page"),
        pytest.param([3, 4, None, None, None, None, 11, 12], [3, 5], [3, 4, 5, 6, 7], id="two lost as well"),
        pytest.param([3, 4, *[None] * 4, 11, 12], [3, 4, 5, 6], [3, 4, 5, 6, 7], id="backs taken for graphs"),
    ],
)
def test_a_graph_sheet_takes_four_numbers_however_many_sides_are_scanned(
    numbers: list[int | None], graphs: list[int], places: list[int] | None
) -> None:
    empty = {"p4": BLANK, "p6": BLANK} if graphs == [3, 5] and len(numbers) > 6 else {}
    seen = found(numbers, **empty, **{f"p{place}": GRAPH for place in graphs})
    assert seen == ([(places, Fault.MISSING)] if places else [])


def test_a_map_without_a_number_takes_none() -> None:
    assert found([3, 4, None, 5, 6], p3=MAP) == []
    assert found([3, 4, None, 6, 7], p3=MAP) == [([3, 4], Fault.MISSING)]
    assert found([3, 4, None, None, 6, 7], p3=MAP) == []  # page 5 was not read
    assert found([3, 4, 5, 6, 7], p3=MAP) == []  # its number is printed on it
    assert found([3, 4, None, None, 5, 6], p3=MAP, p4=BLANK) == []
    assert found([3, 4, None, None, 6, 7], p3=MAP, p4=BLANK) == [([3, 4, 5], Fault.MISSING)]
    assert found([3, 4, None, None, None, 6, 7], p3=MAP, p4=BLANK, p5=BLANK) == []  # that may be page 5
    assert found([3, 4, None, None, 5, 7, 8], p3=MAP) == []  # 6 was read as 5, and page 5 not at all
    blurred = {**MAP, "sharp": False}  # a blurred page of writing may be taken for a map
    assert found([3, 4, None, 6, 7], p3=blurred) == [([3], Fault.UNREADABLE)]


@pytest.mark.parametrize(
    ("numbers", "places"),
    [
        pytest.param([5, 6, 7, 8, None, 2, 3], None, id="a whole booklet"),
        pytest.param([5, 6, 7, None, None, 2, 3], None, id="its last number was not read"),
        pytest.param([5, 6, 7, None, 2, 3], [4, 5], id="page 8 or the next cover is gone"),
    ],
)
def test_a_booklet_has_a_multiple_of_four_pages(numbers: list[int | None], places: list[int] | None) -> None:
    before: list[int | None] = [3, 4]
    shifted = [place + 2 for place in places or []]
    assert found([*before, *numbers]) == ([(shifted, Fault.MISSING)] if places else [])


def test_a_scanned_cover_is_page_1() -> None:
    lost = [None, None, None, None, 6, 7, 8]
    assert found(lost, p1=COVER) == [([2, 3, 4, 5], Fault.MISSING)]
    assert found(lost) == []  # nobody can say whether the cover was scanned
    assert found([None, 3, 4, 5], p1=COVER) == []  # its empty back was not scanned
    assert found([9, 2, 3, 4], p1=COVER) == []  # a number on the cover that is no page number


def test_a_cover_need_not_be_readable() -> None:
    cover = {**COVER, "readable": False, "sharp": True}
    assert found([None, 2, 3, 4], p1=cover) == []
    # Before page 4 comes page 3, so this may be a written page that lies the wrong way.
    assert ([1], Fault.UNREADABLE) in found([None, 4, 5, 6], p1=cover)


def test_one_lost_page_shows_also_beside_an_unread_one() -> None:
    assert found([3, 4, 5, None, 8, 9]) == [([4, 5], Fault.MISSING)]
    assert found([3, 4, 5, None, 8]) == [([4, 5], Fault.MISSING)]


def test_a_written_page_always_counts_so_a_low_number_is_misread() -> None:
    assert found([3, 4, 39, 5, None, 8, 9]) == []  # 6 was read as 5
    assert found([3, 4, None, 5, 6, 7], p3=MAP) == []


@pytest.mark.parametrize(
    ("numbers", "places"),
    [
        pytest.param([3, 4, 5, 6, 39, 8, 7, 9, 10], [6, 7], id="behind a misread number"),
        pytest.param([3, 4, 6, 39, 7, 8], [3, 4], id="one of the two is misread"),
        pytest.param([3, 4, 5, 7, 6, 39], [4, 5], id="before a misread number at the end"),
        pytest.param([3, 4, 5, 6, 7, None, 8, 2, 3], [6, 7], id="at the end of a booklet"),
        pytest.param([3, 4, 39, 5, 7, 8], None, id="too low by one is the usual misread"),
    ],
)
def test_pages_that_changed_places_show_beside_misread_numbers(
    numbers: list[int | None], places: list[int] | None
) -> None:
    assert found(numbers) == ([(places, Fault.SWAPPED)] if places else [])


@pytest.mark.parametrize(
    ("numbers", "places"),
    [
        pytest.param([3, 4, 5, 6, 1, 7, 9, 10, 11, 1, 13, 14], [5, 6], id="cut off to its first digit"),
        pytest.param([2, 3, 32, 32, 5, 7, 32, 9, 32, 11], [4, 5], id="the last page shows from below"),
        pytest.param([3, 4, 5, 6, 1, 7, 9, 10, 11, 12, 13, 14], None, id="misread only once"),
        pytest.param(
            [1, 2, 3, 4, 5, 6, 1, 7, 9, 10], None, id="misread once, and read once where it belongs"
        ),
    ],
)
def test_a_number_that_is_misread_again_and_again_says_nothing(
    numbers: list[int | None], places: list[int] | None
) -> None:
    assert found(numbers) == ([(places, Fault.SWAPPED)] if places else [])


def test_where_the_scan_cuts_off_even_numbers_an_even_one_is_misread() -> None:
    odd_only = [3, None, 5, None, 7, None, 9, None, 11, None, 13, None, 15]
    assert found([*odd_only[:7], None, 10, None, *odd_only[10:]]) == []  # 11 was read as 10
    assert found([*odd_only[:6], None, 9, *odd_only[8:]]) == [([7, 8], Fault.SWAPPED)]


def test_where_numbers_look_too_low_again_and_again_the_gap_may_be_one_page_earlier() -> None:
    # 5, 7 and 9 were read as 4, 6 and 8. So the 10 may be page 11, and page 10 is gone.
    assert found([2, 3, 4, 4, 6, 6, 8, 8, 10, 12, 13]) == [([9, 10], Fault.MISSING)]
    assert found([2, 3, 4, 5, 6, 6, 8, 9, 10, 12, 13]) == [([10], Fault.MISSING)]  # it happened only once
    assert found([2, 3, 4, 4, 6, 6, 8, 8, 10, 13, 14]) == [([10], Fault.MISSING)]  # 11 is gone in any case


def test_a_strange_page_without_a_number_shows_if_the_numbers_count_it() -> None:
    assert found([3, 4, None, 6, 7], p3=STRANGE) == [([3], Fault.FOREIGN)]
    assert found([3, 4, None, 5, 6], p3=STRANGE) == []  # it takes no number, so it is a map
    assert found([3, 4, 5, None], p4=STRANGE) == []


def test_an_empty_page_may_lie_upside_down_but_a_written_one_may_not() -> None:
    turned = {"readable": False, "sharp": True, "strangeness": None, "number_from_below": 5}
    assert found([3, 4, None, 6], p3={**turned, "no_answer": True, "empty": True}) == []
    assert found([3, 4, None, 6], p3=turned) == [([3], Fault.UNREADABLE)]
    blurred = {**turned, "no_answer": True, "empty": True, "sharp": False}
    assert found([3, 4, None, 6], p3=blurred) == [([3], Fault.UNREADABLE)]


def test_the_same_fault_on_pages_beside_each_other_is_one_finding() -> None:
    blurred = {"readable": False}
    assert found([3, 4, None, None, None, 8], p3=blurred, p4=blurred, p5=blurred) == [
        ([3, 4, 5], Fault.UNREADABLE)
    ]
    assert found([3, 4, 5, 6, 7], p2=blurred, p4=blurred) == [
        ([2], Fault.UNREADABLE),
        ([4], Fault.UNREADABLE),
    ]


@given(st.lists(st.one_of(st.none(), st.integers(2, 12)), min_size=1, max_size=7))
def test_no_other_choice_of_numbers_explains_a_book_at_a_lower_cost(printed: list[int | None]) -> None:
    numbers = numbered([Reading(place, number, True) for place, number in enumerate(printed, start=1)])
    whole = explained(numbers)
    _, *believed = whole.believed
    costs = {
        chosen: explained(chosen, whole).cost + ODD * (len(numbers) - len(chosen))
        for count in range(len(numbers) + 1)
        for chosen in combinations(numbers, count)
    }
    assert whole.cost == costs[tuple(believed)] == min(costs.values())
    assert all(explained(chosen, whole) == explained(chosen) for chosen in costs)


@given(
    st.lists(st.one_of(st.none(), st.integers(1, 12)), min_size=10, max_size=10),
    st.sets(st.integers(0, 9), max_size=4),
    st.integers(0, 8),
)
def test_a_change_of_places_is_ruled_out_early_only_if_it_would_not_be_shown(
    misread: list[int | None], where: set[int], swapped: int
) -> None:
    printed = [misread[i] if i in where else i + 3 for i in range(10)]
    printed[swapped : swapped + 2] = reversed(printed[swapped : swapped + 2])
    early = found(printed)
    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(page_order, "_can_be_shown", lambda *_: True)
        assert found(printed) == early


def test_the_hand_on_a_page_that_may_be_empty_is_not_compared() -> None:
    """Ink from the other side shows through an empty page. It is no handwriting of a stranger."""
    seen = {**PLAIN, "no_answer": False}
    assert found([3, 4, 5, 6], p3=seen) == [([3], Fault.FOREIGN)]
    assert found([3, 4, 5, 6], p3={**seen, "may_be_empty": True}) == []


@pytest.mark.parametrize(
    ("page", "faults"),
    [
        pytest.param({"no_answer": True}, [], id="a map"),
        pytest.param({"readable": False}, [([3], Fault.UNREADABLE)], id="a blurred page"),
    ],
)
def test_what_changes_the_ink_is_no_other_hand(
    page: dict[str, Any], faults: list[tuple[list[int], Fault]]
) -> None:
    number = None if "no_answer" in page else 5
    assert found([3, 4, number, 6], p3={**WRITTEN, "strangeness": 5.0, **page}) == faults
