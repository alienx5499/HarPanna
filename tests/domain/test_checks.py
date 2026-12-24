from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pagereader.domain.books import Fault, Finding, Reading
from pagereader.domain.checks import check, check_numbers, joins_to_ask, odd_steps

type Changes = Mapping[str, Any]
type Rules = Callable[[Sequence[Reading]], tuple[Finding, ...]]

both = pytest.mark.parametrize("rules", [check, check_numbers])


def book(*numbers: int | None, **places: Changes) -> list[Reading]:
    """A book where only the numbers are known. `p3={...}` changes what was read at place 3."""
    readings = [Reading(place, number, None, None, True) for place, number in enumerate(numbers, start=1)]
    for name, changes in places.items():
        place = int(name.removeprefix("p"))
        readings[place - 1] = replace(readings[place - 1], **changes)
    return readings


def found(findings: Sequence[Finding]) -> list[tuple[int, Fault]]:
    return [(finding.place, finding.fault) for finding in findings]


CARRIES_ON = {"carries_on": True}
BREAKS_OFF = {"carries_on": False, "starts_answer": False}
NEW_ANSWER = {"carries_on": False, "starts_answer": True}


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
        ([3, 4, 5, 7, 8], 4, "The page number jumps from 5 to 7, so at least 1 page is missing."),
        ([3, 4, 5, 8, 9], 4, "The page number jumps from 5 to 8, so at least 2 pages are missing."),
        ([3, 4, None, 7, 8], 4, "The page number jumps from 4 to 7, so at least 1 page is missing."),
        ([None, None, 5, 7, 8], 4, "The page number jumps from 5 to 7, so at least 1 page is missing."),
        ([5, 6, 7], 1, "The first page number is 5, so at least 2 pages are missing."),
        ([3, 4, 5, 6, None, 4, 5], 6, "The page numbers start again at 4, so at least 2 pages are missing."),
    ],
)
def test_a_jump_in_the_numbers_is_a_missing_page(
    rules: Rules, numbers: list[int | None], place: int, reason: str
) -> None:
    assert rules(book(*numbers)) == (Finding(place, Fault.MISSING, reason),)


@both
def test_an_unread_page_is_not_both_a_graph_sheet_and_the_excuse_for_a_misread(rules: Rules) -> None:
    # Page 5 is gone. "7 is misread and an unread page is a graph sheet" would explain it too, but needs two.
    assert found(rules(book(3, None, None, 7, None, 9, None, 11, 12))) == [(4, Fault.MISSING)]


@pytest.mark.parametrize(
    ("numbers", "steps"),
    [
        pytest.param([2, 4, 5, 6], [(1, 2)], id="the second page is lost"),
        pytest.param([3, 4, 5, 6, 8], [(4, 5)], id="the page before the last is lost"),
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
    assert beside == (Finding(4, Fault.REPEATED, "Page number 5 is also at place 3."),)
    assert found(check_numbers(book(3, 4, 5, 6, 4, 8, 9))) == [(5, Fault.REPEATED)]


def test_pages_that_look_the_same_are_one_finding() -> None:
    reason = "This page looks the same as the one at place 3."
    assert check(book(3, 4, 5, 5, 6, 7, p4={"repeats": 3})) == (Finding(4, Fault.REPEATED, reason),)
    assert found(check(book(3, 4, 5, 6, 5, 8, 9, p5={"repeats": 3}))) == [(5, Fault.REPEATED)]
    assert found(check(book(3, 4, None, None, 6, 7, p4={"repeats": 3}))) == [(4, Fault.REPEATED)]
    assert found(check(book(3, 4, 5, None, 6, 7, p4={"repeats": 3}))) == [(4, Fault.REPEATED)]


def test_two_signals_decide_about_a_repeated_page() -> None:
    assert check(book(3, 4, 5, 5, 6, 7)) == ()  # the same number, but it does not look the same
    assert check(book(3, 4, 5, 6, 7, p3={"repeats": 2})) == ()  # looks the same, but has another number


def test_writing_that_carries_on_clears_only_a_jump_as_large_as_a_graph_sheet() -> None:
    assert check(book(3, 4, 9, 10, p3=CARRIES_ON)) == ()
    assert found(check(book(3, 4, 9, 10))) == [(3, Fault.MISSING)]
    assert found(check(book(3, 4, 9, 10, p3=BREAKS_OFF))) == [(3, Fault.MISSING)]
    assert found(check(book(3, 4, 6, 7, p3=CARRIES_ON))) == [(3, Fault.MISSING)]


def test_a_missing_page_is_shown_where_the_writing_breaks_off() -> None:
    assert found(check(book(3, 4, None, 7, 8, p3=BREAKS_OFF))) == [(3, Fault.MISSING)]
    assert found(check(book(3, 4, None, 7, 8, p3=NEW_ANSWER))) == [(4, Fault.MISSING)]


@pytest.mark.parametrize(("own", "following"), [(BREAKS_OFF, NEW_ANSWER), (NEW_ANSWER, BREAKS_OFF)])
def test_a_page_that_fits_neither_neighbour_is_from_another_book(own: Changes, following: Changes) -> None:
    reason = "The writing does not carry on from the page before, nor into the next page."
    readings = book(3, 4, 5, 6, 7, p3=own, p4=following)
    assert check(readings) == (Finding(3, Fault.FOREIGN, reason),)
    assert check_numbers(readings) == ()


@pytest.mark.parametrize(
    "readings",
    [
        pytest.param(book(3, 4, 5, 6, p3=BREAKS_OFF), id="only one side breaks off"),
        pytest.param(book(3, 4, 5, 6, p3=BREAKS_OFF, p4=CARRIES_ON), id="the other side carries on"),
        pytest.param(book(3, 4, 5, 6, p3=NEW_ANSWER, p4=NEW_ANSWER), id="new answers explain both"),
        pytest.param(
            book(3, 4, 5, 6, p3={"carries_on": False}, p4={"carries_on": False}),
            id="nobody knows whether a new answer starts",
        ),
        pytest.param(book(3, 4, None, 5, 6, p3=BREAKS_OFF, p4=BREAKS_OFF), id="map sheet"),
    ],
)
def test_a_break_that_proves_nothing_passes(readings: list[Reading]) -> None:
    assert check(readings) == ()


def test_one_fault_gives_one_finding() -> None:
    unreadable = {"readable": False, **BREAKS_OFF}
    broken: dict[str, Changes] = {f"p{place}": BREAKS_OFF for place in (4, 5, 6)}
    blurred = book(3, 4, 5, None, 7, 8, 9, **{**broken, "p4": unreadable})
    assert found(check(blurred)) == [(4, Fault.UNREADABLE)]
    assert found(check(book(3, 4, 4, p3={"readable": False, "repeats": 2}))) == [(3, Fault.UNREADABLE)]
    assert not check(book(3, 4, 5, p2={"readable": None}))
    assert found(check(book(3, 4, 5, 6, 7, 8, 9, **broken))) == [(4, Fault.FOREIGN)]
    assert found(check(book(3, 4, 5, 7, 8, 9, 10, **broken))) == [(4, Fault.MISSING)]


tells = st.sampled_from([True, False, None])
pages = st.tuples(st.none() | st.integers(0, 40), tells, tells, st.booleans())


@given(st.lists(pages, max_size=12))
def test_any_reading_gives_ordered_findings_with_one_per_place(
    read: list[tuple[int | None, bool | None, bool | None, bool]],
) -> None:
    readings = [Reading(place, *values) for place, values in enumerate(read, start=1)]
    for rules in (check, check_numbers):
        places = [finding.place for finding in rules(readings)]
        assert places == sorted(set(places))
        assert set(places) <= {reading.place for reading in readings}


@given(
    st.lists(st.tuples(st.booleans(), tells, tells, st.integers(0, 9)), min_size=6, max_size=12),
    st.integers(0, 6),
)
def test_asking_only_what_can_matter_finds_the_same(
    read: list[tuple[bool, bool | None, bool | None, int]], lost: int
) -> None:
    """Pages are lost after place 3. Some numbers are not read, and a few pages are unreadable."""
    everything = [
        Reading(place, place + 2 + lost * (place > 3) if numbered else None, starts, carries, odd > 0)
        for place, (numbered, starts, carries, odd) in enumerate(read, start=1)
    ]
    readings = [replace(reading, starts_answer=None, carries_on=None) for reading in everything]
    known: set[int] = set()
    while wanted := joins_to_ask(readings) - known:
        known |= wanted
        for place in wanted:
            told = everything[place - 1]
            starts = told.starts_answer if told.carries_on is False else None
            readings[place - 1] = replace(told, starts_answer=starts)
    assert check(readings) == check(everything)


def test_a_join_that_cannot_matter_is_not_asked() -> None:
    good = book(3, 4, 5, 6, 7, 8)
    assert joins_to_ask(good) == {2, 4, 6}
    assert joins_to_ask([*good[:3], replace(good[3], carries_on=False), *good[4:]]) == {2, 3, 4, 5, 6}
    assert joins_to_ask(book(3, 4, 5, 9, 10, 11)) >= {4}  # the jump


@given(st.integers(1, 3), st.integers(8, 40), st.data())
def test_a_removed_page_is_found_once(first: int, pages: int, data: st.DataObject) -> None:
    gone = data.draw(st.integers(3, pages - 3))
    numbers = [first + index for index in range(pages) if index != gone]
    for rules in (check, check_numbers):
        assert found(rules(book(*numbers))) == [(gone + 1, Fault.MISSING)]


def test_a_page_in_another_hand_is_from_another_book() -> None:
    readings = book(3, 4, 5, 6, p1={"strangeness": 1.9}, p3={"strangeness": 2.1})
    assert check(readings) == (
        Finding(3, Fault.FOREIGN, "The handwriting is not like the rest of the book."),
    )
    assert check_numbers(readings) == ()


@pytest.mark.parametrize(
    ("changes", "faults"),
    [
        pytest.param({"number": None}, [], id="a map or a cover"),
        pytest.param({"readable": False}, [(3, Fault.UNREADABLE)], id="a blurred page"),
    ],
)
def test_what_changes_the_ink_is_no_other_hand(changes: Changes, faults: list[tuple[int, Fault]]) -> None:
    assert found(check(book(3, 4, 5, 6, p3={"strangeness": 5.0, **changes}))) == faults
