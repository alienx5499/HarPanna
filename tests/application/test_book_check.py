from dataclasses import replace
from pathlib import Path

import pytest

from pagereader.adapters.case_files import load_pins
from pagereader.adapters.scan_files import load_scans
from pagereader.application.book_check import (
    NEARLY_THE_SAME,
    Seen,
    ask_all,
    questions,
    read_scan,
    rounds,
    seen_so_far,
)
from pagereader.domain.answers import Answer, Question
from pagereader.domain.books import Reading, Scan, Sheet
from pagereader.domain.errors import CannotContinue
from pagereader.domain.handwriting import NOTHING, TRAITS, Hand
from pagereader.domain.pages import IN_FOCUS, LOOK_WIDTH, Damage, Pin, likeness
from pagereader.domain.questions import KIND, LEAST_SURE, NUMBER, READABLE
from tests.stand_ins import answer, pins_of

RECORDED = Path(__file__).parents[2] / "data" / "books-2018"

BOOK = tuple(Sheet("book", page) for page in (1, 2, 3))
SCAN = Scan("book", "maths", BOOK)


class Scripted:
    """Says what the test wants, or else what fits a good page."""

    identity = "scripted"

    def __init__(self, **said: tuple[str, float]) -> None:
        self.said = said
        self.usual = {NUMBER: "5", READABLE: "Yes", KIND: "writing"}
        self.names = {NUMBER: "number", READABLE: "readable", KIND: "kind"}

    def ask(self, picture: str, question: Question) -> Answer:
        name = "below" if picture.endswith("from below") else self.names[question]
        text, sure = self.said.get(name, (self.usual[question], 0.9))
        return answer(text, sure)


def test_each_answer_lands_in_its_reading() -> None:
    said = read_scan(SCAN, pins_of(SCAN), Scripted())
    assert said == tuple(Reading(place, number=5, readable=True) for place in (1, 2, 3))


@pytest.mark.parametrize("word", ["Yes", "No"])
def test_an_unsure_answer_is_no_proof(word: str) -> None:
    unsure = Scripted(readable=(word, 0.4))
    assert read_scan(SCAN, pins_of(SCAN), unsure)[0].readable is None


def test_a_clear_no_makes_a_page_unreadable() -> None:
    assert not read_scan(SCAN, pins_of(SCAN), Scripted(readable=("No", 0.7)))[0].readable


def test_a_map_that_is_called_unreadable_has_no_answer_on_it() -> None:
    pins = pins_of(SCAN)
    for page, steepest in ((1, IN_FOCUS), (2, IN_FOCUS - 1)):
        pins[f"book/{page} 0-1"] = replace(pins[f"book/{page} 0-1"], steepest=steepest)
    readings = read_scan(SCAN, pins, Scripted(readable=("No", 0.9), kind=("map", 0.9)))
    assert [(each.readable, each.no_answer) for each in readings] == [(False, True)] * 3
    assert [each.sharp for each in readings] == [True, False, False]


@pytest.mark.parametrize(
    ("word", "seen"), [("map", (True, False)), ("Graph.", (False, True)), ("empty", (False, False))]
)
def test_a_map_and_a_graph_sheet_are_told_apart(word: str, seen: tuple[bool, bool]) -> None:
    reading = read_scan(SCAN, pins_of(SCAN), Scripted(readable=("No", 0.9), kind=(word, 0.9)))[0]
    assert (reading.is_map, reading.is_graph) == seen


@pytest.mark.parametrize(
    ("said", "may_be_empty"),
    [
        ({"readable": ("No", 0.9), "kind": ("writing", LEAST_SURE - 0.01)}, True),
        ({"readable": ("No", 0.9), "kind": ("writing", LEAST_SURE)}, False),
        ({}, False),
    ],
)
def test_a_page_may_be_empty_when_the_reader_is_not_sure_what_is_on_it(
    said: dict[str, tuple[str, float]], may_be_empty: bool
) -> None:
    assert read_scan(SCAN, pins_of(SCAN), Scripted(**said))[0].may_be_empty is may_be_empty


def test_that_nothing_darkens_the_paper_comes_from_what_was_measured() -> None:
    pins = pins_of(SCAN)
    pins["book/1 0-1"] = replace(pins["book/1 0-1"], hand=Hand("00" * TRAITS, 9_000, unmarked=True))
    assert [each.unmarked for each in read_scan(SCAN, pins, Scripted())] == [True, False, False]


def test_a_page_without_a_number_is_looked_at_from_below() -> None:
    said = read_scan(SCAN, pins_of(SCAN), Scripted(number=("none", 0.9), below=("7", 0.9)))[0]
    assert (said.number, said.number_from_below) == (None, 7)
    assert read_scan(SCAN, pins_of(SCAN), Scripted(below=("7", 0.9)))[0].number_from_below is None


def test_the_second_round_asks_only_where_the_first_leaves_a_doubt() -> None:
    pins = pins_of(SCAN)
    first, second = rounds([SCAN, SCAN], pins)
    assert first(Scripted()) == questions([SCAN], pins)
    assert second(Scripted()) == []
    unread = second(Scripted(number=("none", 0.9)))
    assert unread == [(f"book_{page} 0-0.26 from below", NUMBER) for page in (1, 2, 3)]
    assert second(Scripted(readable=("No", 0.9))) == [(f"book_{page} 0-1", KIND) for page in (1, 2, 3)]


def test_no_second_question_is_asked_about_an_unused_page() -> None:
    pins = pins_of(SCAN)
    pins["book/3 0-1"] = replace(pins["book/3 0-1"], look="", hand=NOTHING)
    _, second = rounds([SCAN], pins)
    assert len(second(Scripted(number=("none", 0.9)))) == 2


def test_a_repeated_page_points_to_its_first_place() -> None:
    twice = Scan("twice", "maths", (*BOOK, BOOK[1]))
    assert [r.repeats for r in read_scan(twice, pins_of(twice), Scripted())] == [None, None, None, 2]


def test_a_page_seen_twice_before_points_to_the_later_place() -> None:
    thrice = Scan("thrice", "maths", (BOOK[0], BOOK[0], BOOK[1], BOOK[0]))
    assert [r.repeats for r in read_scan(thrice, pins_of(thrice), Scripted())] == [None, 1, None, 2]


def test_pages_with_nearly_the_same_layout_are_not_twins() -> None:
    pins = pins_of(SCAN)
    page = pins["book/1 0-1"].look
    three_more_lines = page[: 41 * LOOK_WIDTH] + "1" * 3 * LOOK_WIDTH
    assert 0.8 < likeness(page, three_more_lines) < NEARLY_THE_SAME
    pins["book/3 0-1"] = Pin("three", three_more_lines)
    assert [r.repeats for r in read_scan(SCAN, pins, Scripted())] == [None, None, None]


def test_only_whole_pages_are_compared() -> None:
    pins = pins_of(SCAN)
    pins["book/3 0-0.26"] = pins["book/1 0-0.26"]
    assert [r.repeats for r in read_scan(SCAN, pins, Scripted())] == [None, None, None]
    pins["book/2 0-1"] = pins["book/1 0-1"]
    assert [r.repeats for r in read_scan(SCAN, pins, Scripted())] == [None, 1, None]


def test_the_one_page_scanned_twice_is_found_in_the_published_books() -> None:
    pins = load_pins(RECORDED)
    twins = {
        (scan.id, reading.place): reading.repeats
        for scan in load_scans(RECORDED)
        if scan.as_published
        for reading in read_scan(scan, pins, Scripted())
        if reading.repeats
    }
    assert twins == {("12-12_055_accountancy", 14): 13}


def test_a_view_in_many_scans_is_one_question() -> None:
    cut = Scan("cut", "maths", (BOOK[0], BOOK[2]))
    pins = pins_of(SCAN, cut)
    alone = questions([SCAN], pins)
    assert len(alone) == 3 * 2
    assert questions([SCAN, SCAN, cut], pins) == alone


def test_two_views_that_look_the_same_are_one_question() -> None:
    pins = pins_of(SCAN)
    pins["book/2 0-1"] = pins["book/1 0-1"]
    assert len(questions([SCAN], pins)) == 3 * 2 - 1


def test_a_damaged_page_is_asked_about_anew() -> None:
    blurred = Scan("blurred", "maths", (Sheet("book", 1, Damage.BLURRED), *BOOK[1:]))
    pins = pins_of(SCAN, blurred)
    assert len(questions([SCAN, blurred], pins)) - len(questions([SCAN], pins)) == 2


def test_a_view_without_a_picture_stops_the_run() -> None:
    with pytest.raises(CannotContinue, match=r"book/1 0-0\.26 has no pinned picture"):
        questions([SCAN], {})


def test_one_failure_does_not_stop_the_rest() -> None:
    class Failing(Scripted):
        def ask(self, picture: str, question: Question) -> Answer:
            if picture == "bad":
                raise CannotContinue("no memory")
            return super().ask(picture, question)

    told: list[int] = []
    with pytest.raises(CannotContinue, match=r"1 of 3 failed:\n- no memory"):
        ask_all([("a", NUMBER), ("bad", NUMBER), ("b", NUMBER)], Failing(), lambda done, _: told.append(done))
    assert told == [1, 2, 3]


def test_a_place_waits_until_nothing_about_it_is_left_to_ask() -> None:
    pins = pins_of(SCAN)
    wanted = questions([SCAN], pins)
    assert seen_so_far(SCAN, pins, Scripted(), wanted[3:]) == [
        Seen(1, number=5, waits=False),
        Seen(2, number=5, waits=True),
        Seen(3, number=None, waits=True),
    ]


def test_a_place_with_a_doubt_waits_again_and_keeps_its_number() -> None:
    pins, reader = pins_of(SCAN), Scripted(readable=("No", 0.9))
    _, second = rounds([SCAN], pins)
    assert not any(seen.waits for seen in seen_so_far(SCAN, pins, reader, []))
    again = seen_so_far(SCAN, pins, reader, second(reader)[1:])
    assert [(seen.number, seen.waits) for seen in again] == [(5, False), (5, True), (5, True)]


def test_nothing_waits_at_an_empty_page() -> None:
    pins = pins_of(SCAN) | {key: Pin("", hand=NOTHING) for key in pins_of(Scan("book", "maths", BOOK[1:2]))}
    assert seen_so_far(SCAN, pins, Scripted(), questions([SCAN], pins))[1] == Seen(2, None, waits=False)


def test_the_time_left_follows_the_pace_so_far(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = iter([0, 4, 6, 9])
    monkeypatch.setattr("pagereader.application.book_check.monotonic", lambda: next(clock))
    left: list[float] = []
    ask_all(
        [("a", NUMBER), ("b", NUMBER), ("c", NUMBER)], Scripted(), lambda _, seconds: left.append(seconds)
    )
    assert left == [8, 3, 0]


def test_the_hand_of_each_page_is_compared_with_its_book() -> None:
    six = Scan("six", "maths", tuple(Sheet("book", page) for page in range(1, 7)))
    pins = pins_of(six)
    for page in range(1, 7):
        shares = bytearray(TRAITS)
        shares[0 if page != 4 else 9], shares[20 + page] = 200, 20
        key = f"book/{page} 0-1"
        pins[key] = replace(pins[key], hand=Hand(shares.hex(), 50_000))
    told = [reading.strangeness or 0 for reading in read_scan(six, pins, Scripted())]
    assert max(told) == told[3] > 2


def test_every_undamaged_page_of_the_books_has_its_hand_pinned() -> None:
    whole = [pin for key, pin in load_pins(RECORDED).items() if key.endswith(" 0-1") and "+" not in key]
    assert len(whole) == 454
    assert all(pin.hand for pin in whole)


def test_unused_pages_at_the_end_are_neither_unreadable_nor_repeated() -> None:
    """Both look the same, and a reader calls them not readable. Their printed numbers still count."""
    pins = pins_of(SCAN)
    for page in (2, 3):
        pins[f"book/{page} 0-1"] = replace(pins["book/2 0-1"], look="", hand=NOTHING)
    said = read_scan(SCAN, pins, Scripted(readable=("No", 0.9)))
    assert [(r.number, r.readable, r.repeats) for r in said[1:]] == [(5, None, None)] * 2
    assert said[0].readable is False
