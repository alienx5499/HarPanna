from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pagereader.domain.books import Fault, Finding, Reading
from pagereader.domain.checks import check, check_numbers
from pagereader.domain.page_numbers import odd_steps

type Changes = Mapping[str, Any]
type Rules = Callable[[Sequence[Reading]], tuple[Finding, ...]]

both = pytest.mark.parametrize("rules", [check, check_numbers])


def book(*numbers: int | None, **places: Changes) -> list[Reading]:
    """A book where only the numbers are known. `p3={...}` changes what was read at place 3."""
    readings = [Reading(place, number, readable=True) for place, number in enumerate(numbers, start=1)]
    for name, changes in places.items():
        place = int(name.removeprefix("p"))
        readings[place - 1] = replace(readings[place - 1], **changes)
    return readings


def found(findings: Sequence[Finding]) -> list[tuple[int, Fault]]:
    return [(finding.place, finding.fault) for finding in findings]


@both
@pytest.mark.parametrize(
    "numbers",
    [
        pytest.param([], id="no pages"),
        pytest.param([None, None], id="no numbers"),
        pytest.param([3, 4, 5, 6], id="starts after the cover"),
        pytest.param([None, 3, 4, None, 6], id="numbers that were not read"),
        pytest.param([3, 4, None, 5, 6], id="map sheet"),
        pytest.param([3, 4, None, 9, 10], id="graph sheet"),
        pytest.param([3, 4, None, None, 10, 11], id="graph sheet beside an unread page"),
        pytest.param([2, 3, 4, None, 2, 3], id="extra booklet with an unread cover"),
        pytest.param([2, 3, 4, 1, 2, 3], id="extra booklet with a numbered cover"),
        pytest.param([3, 32, 5, 32, 7, 32, 9], id="the last page shows from below"),
        pytest.param([3, 4, 5, 6, 19], id="one odd number at the end"),
    ],
)
def test_a_whole_book_passes(rules: Rules, numbers: list[int | None]) -> None:
    assert rules(book(*numbers)) == ()


@both
@pytest.mark.parametrize(
    ("numbers", "place", "reason"),
    [
        ([3, 4, 5, 7, 8], 4, "The printed numbers jump from 5 to 7, so at least 1 page is missing."),
        ([3, 4, 5, 8, 9], 4, "The printed numbers jump from 5 to 8, so at least 2 pages are missing."),
        ([3, 4, None, 7, 8], 4, "The printed numbers jump from 4 to 7, so at least 1 page is missing."),
        ([None, None, 5, 7, 8], 4, "The printed numbers jump from 5 to 7, so at least 1 page is missing."),
        ([2, 4, 5, 6], 2, "The printed numbers jump from 2 to 4, so at least 1 page is missing."),
        ([3, 4, 5, 6, 8], 5, "The printed numbers jump from 6 to 8, so at least 1 page is missing."),
        ([5, 6, 7], 1, "The first printed number is 5, so at least 2 pages are missing."),
        (
            [3, 4, 5, 6, None, 4, 5],
            6,
            "The printed numbers start again at 4, so at least 2 pages are missing.",
        ),
    ],
)
def test_a_jump_in_the_numbers_is_a_missing_page(
    rules: Rules, numbers: list[int | None], place: int, reason: str
) -> None:
    (one,) = rules(book(*numbers))
    assert (one.place, one.fault, one.reason) == (place, Fault.MISSING, reason)


@both
def test_a_gap_beside_unread_pages_names_the_whole_stretch(rules: Rules) -> None:
    (one,) = rules(book(3, 4, None, None, 8, 9))
    assert (list(one.places), one.where) == ([3, 4, 5], "pages 3 to 5")
    (one,) = rules(book(3, 4, 6, 7))
    assert (list(one.places), one.where) == ([3], "page 3")


@pytest.mark.parametrize(
    ("numbers", "places", "seen"),
    [
        ([3, 4, 6, 5, 7, 8], [3, 4], "6, 5"),
        ([3, 4, 8, 7, 6, 5, 9], [3, 4, 5, 6], "8, 7, 6, 5"),
        ([3, 4, 7, 5, 6, 8], [3, 4, 5], "7, 5, 6"),
        ([3, 4, None, 7, 6, 8], [4, 5], "7, 6"),
        ([4, 3, 5, 6], [1, 2], "4, 3"),
        ([3, 4, 5, 7, 6], [4, 5], "7, 6"),
        ([3, 4, 6, 7, 5, 8, 9], [3, 4, 5], "6, 7, 5"),
        ([3, 4, 7, 8, 5, 6, 9, 10], [3, 4, 5, 6], "7, 8, 5, 6"),
    ],
)
def test_neighbours_in_the_wrong_order_are_one_finding(
    numbers: list[int | None], places: list[int], seen: str
) -> None:
    (one,) = check(book(*numbers))
    assert (list(one.places), one.fault) == (places, Fault.SWAPPED)
    assert one.reason == f"The printed numbers follow each other as {seen}."


@pytest.mark.parametrize(
    "numbers",
    [
        pytest.param([3, 4, 5, 4, 7, 8], id="6 read as 4"),
        pytest.param([3, 4, 9, 8, 7, 8], id="two misread numbers that do not belong there"),
        pytest.param([3, 4, 6, None, 5, 7, 8], id="a page without a number between them"),
        pytest.param([3, 4, None, 5, 8, 9], id="nobody can say where page 5 belongs"),
        pytest.param([3, 4, 6, 6, 7, 8], id="the place it belongs to has a number"),
    ],
)
def test_numbers_that_do_not_belong_there_are_no_wrong_order(numbers: list[int | None]) -> None:
    assert Fault.SWAPPED not in {fault for _, fault in found(check(book(*numbers)))}


@pytest.mark.parametrize(
    ("numbers", "places", "reason"),
    [
        ([3, None, 5, None, None, 7, 9], [5, 6], "The page with the printed number 7 should come as page 5."),
        ([3, 4, 6, None, 7, 8], [3, 4], "The page with the printed number 6 should come as page 4."),
    ],
)
def test_a_page_beside_an_unread_one_shows_that_they_changed_places(
    numbers: list[int | None], places: list[int], reason: str
) -> None:
    (one,) = check(book(*numbers))
    assert (list(one.places), one.fault, one.reason) == (places, Fault.SWAPPED, reason)


def test_a_misread_low_number_is_no_extra_booklet() -> None:
    assert check(book(35, None, None, 11, 3, None, 41, None, 43)) == check(
        book(35, *[None] * 5, 41, None, 43)
    )


@both
def test_an_unread_page_is_not_both_a_graph_sheet_and_the_excuse_for_a_misread(rules: Rules) -> None:
    # Page 5 is gone. "7 is misread and an unread page is a graph sheet" would explain it too, but needs two.
    assert found(rules(book(3, None, None, 7, None, 9, None, 11, 12))) == [(4, Fault.MISSING)]


@pytest.mark.parametrize(
    ("numbers", "steps"),
    [
        pytest.param([3, 4, 5, 6, 9], [(4, 5)], id="two pages before the last are lost, or it is misread"),
        pytest.param([3, 4, None, 9, 10], [(2, 4)], id="graph sheet"),
        pytest.param([3, 32, 5, 32, 7], [], id="misread numbers"),
        pytest.param([3, 4, None, None, 5], [], id="map sheets"),
    ],
)
def test_an_odd_step_that_passes_can_still_be_shown(
    numbers: list[int | None], steps: list[tuple[int, int]]
) -> None:
    assert check(book(*numbers)) == ()
    assert [(before.place, after.place) for before, after in odd_steps(book(*numbers))] == steps


def test_the_numbers_find_a_page_that_is_there_twice() -> None:
    beside = check_numbers(book(3, 4, 5, 5, 6, 7))
    assert beside == (Finding(4, Fault.REPEATED, "Page 3 has the same printed number, 5."),)
    assert found(check_numbers(book(3, 4, 5, 6, 4, 8, 9))) == [(5, Fault.REPEATED)]


def test_pages_that_look_the_same_are_one_finding() -> None:
    reason = "This page looks the same as page 3."
    assert check(book(3, 4, 5, 5, 6, 7, p4={"repeats": 3})) == (Finding(4, Fault.REPEATED, reason),)
    assert found(check(book(3, 4, None, None, 6, 7, p4={"repeats": 3}))) == [(4, Fault.REPEATED)]
    assert found(check(book(3, 4, 5, None, 6, 7, p4={"repeats": 3}))) == [(4, Fault.REPEATED)]


@pytest.mark.parametrize(
    ("numbers", "places"),
    [
        pytest.param([3, 4, 5, 6, 5, 8, 9], [5, 6], id="page 7 is gone"),
        pytest.param([3, 4, 5, 6, 5, 7, 8], None, id="no page is gone"),
        pytest.param([3, 4, 5, None, 5, 7, 8], None, id="an unread page is page 6"),
        pytest.param([5, 6, 7, 8, 5, 9], [1], id="the first pages are gone"),
    ],
)
def test_a_copy_does_not_stand_for_a_page_that_is_gone(
    numbers: list[int | None], places: list[int] | None
) -> None:
    findings = check(book(*numbers, p5={"repeats": 1 if numbers[0] == 5 else 3}))
    assert (5, Fault.REPEATED) in found(findings)
    assert [list(one.places) for one in findings if one.fault is Fault.MISSING] == (
        [places] if places else []
    )


def test_two_signals_decide_about_a_repeated_page() -> None:
    assert check(book(3, 4, 5, 5, 6, 7)) == ()  # the same number, but it does not look the same
    assert check(book(3, 4, 5, 6, 7, p3={"repeats": 2})) == ()  # looks the same, but has another number


def test_one_fault_gives_one_finding() -> None:
    both_ways = book(3, 4, 4, p3={"readable": False, "repeats": 2, "strangeness": 5.0})
    assert found(check(both_ways)) == [(3, Fault.UNREADABLE)]
    assert found(check(book(3, 4, 5, 7, 8, p4={"strangeness": 5.0}))) == [(4, Fault.MISSING)]
    assert not check(book(3, 4, 5, p2={"readable": None}))


pages = st.tuples(st.none() | st.integers(0, 40), st.sampled_from([True, False, None]))


@given(st.lists(pages, max_size=12))
def test_any_reading_gives_ordered_findings_with_one_per_place(
    read: list[tuple[int | None, bool | None]],
) -> None:
    readings = [Reading(place, *values) for place, values in enumerate(read, start=1)]
    for rules in (check, check_numbers):
        places = [finding.place for finding in rules(readings)]
        assert places == sorted(set(places))
        assert set(places) <= {reading.place for reading in readings}


@given(st.integers(1, 3), st.integers(8, 40), st.data())
def test_a_removed_page_is_found_once(first: int, pages: int, data: st.DataObject) -> None:
    gone = data.draw(st.integers(1, pages - 2))
    numbers = [first + index for index in range(pages) if index != gone]
    for rules in (check, check_numbers):
        assert found(rules(book(*numbers))) == [(gone + 1, Fault.MISSING)]


def test_a_sharp_map_or_graph_sheet_is_not_unreadable() -> None:
    plain = {"readable": False, "no_answer": True}
    assert not check(book(3, 4, None, 5, p3={**plain, "sharp": True}))
    assert not check(book(3, 4, 5, 6, p3={**plain, "sharp": True, "strangeness": 5.0}))
    assert found(check(book(3, 4, None, 5, p3=plain))) == [(3, Fault.UNREADABLE)]
    assert found(check(book(3, 4, None, 5, p3={"readable": False}))) == [(3, Fault.UNREADABLE)]


@pytest.mark.parametrize(
    ("number", "sharp", "passes"),
    [(5, True, True), (5, False, False), (32, True, False), (None, True, False)],
)
def test_a_sharp_page_with_its_own_number_at_the_top_can_be_read(
    number: int | None, sharp: bool, passes: bool
) -> None:
    findings = check(book(3, 4, number, 6, 7, p3={"readable": False, "sharp": sharp}))
    assert found(findings) == ([] if passes else [(3, Fault.UNREADABLE)])


def test_a_sharp_page_on_which_nothing_darkens_the_paper_is_not_unreadable() -> None:
    """A struck page that shows the writing on its back is often called unreadable."""
    struck = {"readable": False, "unmarked": True}
    assert not check(book(3, 4, None, 6, 7, p3={**struck, "sharp": True}))
    assert found(check(book(3, 4, None, 6, 7, p3=struck))) == [(3, Fault.UNREADABLE)]
    turned = check(book(3, 4, None, 6, 7, p3={**struck, "sharp": True, "number_from_below": 5}))
    assert found(turned) == [(3, Fault.UNREADABLE)]


@pytest.mark.parametrize(
    ("numbers", "place", "number"),
    [
        ([3, 4, None, 6], 3, 5),
        ([None, 4, 5], 1, 3),
        ([3, 4, None], 3, 5),
        ([3, None, None, 6], 3, 5),
        ([3, 32, None, 6], 3, 5),
    ],
)
def test_a_page_with_the_right_number_after_a_half_turn_is_upside_down(
    numbers: list[int | None], place: int, number: int
) -> None:
    (one,) = check(book(*numbers, **{f"p{place}": {"number_from_below": number}}))
    assert (one.place, one.fault) == (place, Fault.UNREADABLE)
    assert one.reason == f"This page is not the right way up. The number printed on it is {number}."


def test_a_book_that_lies_upside_down_has_every_page_flagged() -> None:
    book_upside_down = book(*[None] * 4, **{f"p{n}": {"number_from_below": n + 2} for n in range(1, 5)})
    assert found(check(book_upside_down)) == [(place, Fault.UNREADABLE) for place in range(1, 5)]


@pytest.mark.parametrize(
    ("numbers", "number"),
    [([3, 4, None, 6], 11), ([3, 4, None, 6], 4), ([3, 4, None, None], 9), ([None, None, None], 5)],
)
def test_another_number_after_a_half_turn_is_from_something_else(
    numbers: list[int | None], number: int
) -> None:
    assert not check(book(*numbers, p3={"number_from_below": number}))


def test_a_page_in_another_hand_is_from_another_book() -> None:
    readings = book(3, 4, 5, 6, p1={"strangeness": 1.6}, p3={"strangeness": 1.61})
    assert check(readings) == (
        Finding(3, Fault.FOREIGN, "The handwriting is not like the rest of the book."),
    )
    assert check_numbers(readings) == ()


@pytest.mark.parametrize(
    ("changes", "faults"),
    [
        pytest.param({"number": None, "no_answer": True}, [], id="a map"),
        pytest.param({"readable": False}, [(3, Fault.UNREADABLE)], id="a blurred page"),
    ],
)
def test_what_changes_the_ink_is_no_other_hand(changes: Changes, faults: list[tuple[int, Fault]]) -> None:
    assert found(check(book(3, 4, 5, 6, p3={"strangeness": 5.0, **changes}))) == faults
