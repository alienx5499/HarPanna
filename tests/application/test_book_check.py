from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from pagereader.adapters.case_files import load_pins
from pagereader.adapters.scan_files import load_scans
from pagereader.application.book_check import NEARLY_THE_SAME, ask_all, questions, read_scan
from pagereader.domain.answers import Answer, Question, Token
from pagereader.domain.books import Reading, Scan, Sheet
from pagereader.domain.errors import CannotContinue
from pagereader.domain.handwriting import NOTHING, PAIRS, Hand
from pagereader.domain.pages import LOOK_WIDTH, Damage, Pin, likeness
from pagereader.domain.questions import CARRIES_ON, NUMBER, READABLE, STARTS_ANSWER

RECORDED = Path(__file__).parents[2] / "data" / "answer-books"
type PinsOf = Callable[..., dict[str, Pin]]

BOOK = tuple(Sheet("book", page) for page in (1, 2, 3))
SCAN = Scan("book", "maths", BOOK)


class Scripted:
    """Says what the test wants, or else what fits a good page."""

    identity = "scripted"

    def __init__(self, **said: tuple[str, float]) -> None:
        self.said = said
        self.usual = {NUMBER: "5", STARTS_ANSWER: "No", CARRIES_ON: "Yes. The", READABLE: "Yes"}
        self.names = {NUMBER: "number", STARTS_ANSWER: "starts", CARRIES_ON: "carries", READABLE: "readable"}

    def ask(self, picture: str, question: Question) -> Answer:
        text, sure = self.said.get(self.names[question], (self.usual[question], 0.9))
        return Answer(text, (Token(text, sure),), seconds=1, stopped=True)


def test_each_answer_lands_in_its_reading(pins_of: PinsOf) -> None:
    assert read_scan(SCAN, pins_of(SCAN), Scripted()) == (
        Reading(1, number=5, starts_answer=None, carries_on=None, readable=True),
        Reading(2, number=5, starts_answer=None, carries_on=True, readable=True),
        # Page 2 carries on from page 1, so no answer about this join can hold the book.
        Reading(3, number=5, starts_answer=None, carries_on=None, readable=True),
    )
    broken = read_scan(SCAN, pins_of(SCAN), Scripted(carries=("No", 0.9)))
    assert [(r.starts_answer, r.carries_on) for r in broken] == [(None, None), (False, False), (False, False)]


def test_a_question_that_hangs_on_an_answer_is_listed_once_that_answer_is_there(pins_of: PinsOf) -> None:
    class Nobody(Scripted):
        def ask(self, picture: str, question: Question) -> Answer:
            raise CannotContinue("nothing is recorded")

    pins = pins_of(SCAN)
    first = questions([SCAN], pins, Nobody())
    assert {question for _, question in first} == {NUMBER, READABLE}
    whole = questions([SCAN], pins, Scripted())
    assert whole == [*first, ("book_1 0.5-1 + book_2 0.04-0.54", CARRIES_ON)]
    broken = questions([SCAN], pins, Scripted(carries=("No", 0.9)))
    more = {"book_2 0-0.34", "book_3 0-0.34", "book_2 0.5-1 + book_3 0.04-0.54"}
    assert {picture for picture, _ in broken[len(whole) :]} == more


@pytest.mark.parametrize("word", ["Yes", "No"])
def test_an_unsure_answer_is_no_proof(word: str, pins_of: PinsOf) -> None:
    unsure = Scripted(starts=(word, 0.4), carries=(word, 0.4), readable=(word, 0.4))
    last = read_scan(SCAN, pins_of(SCAN), unsure)[-1]
    assert (last.starts_answer, last.carries_on, last.readable) == (None, None, None)


def test_a_clear_no_makes_a_page_unreadable(pins_of: PinsOf) -> None:
    assert not read_scan(SCAN, pins_of(SCAN), Scripted(readable=("No", 0.6)))[0].readable


def test_a_repeated_page_points_to_its_first_place(pins_of: PinsOf) -> None:
    twice = Scan("twice", "maths", (*BOOK, BOOK[1]))
    assert [r.repeats for r in read_scan(twice, pins_of(twice), Scripted())] == [None, None, None, 2]


def test_pages_with_nearly_the_same_layout_are_not_twins(pins_of: PinsOf) -> None:
    pins = pins_of(SCAN)
    page = pins["book/1 0-1"].look
    three_more_lines = page[: 41 * LOOK_WIDTH] + "1" * 3 * LOOK_WIDTH
    assert 0.8 < likeness(page, three_more_lines) < NEARLY_THE_SAME
    pins["book/3 0-1"] = Pin("three", three_more_lines)
    assert [r.repeats for r in read_scan(SCAN, pins, Scripted())] == [None, None, None]


def test_only_whole_pages_are_compared(pins_of: PinsOf) -> None:
    pins = pins_of(SCAN)
    for band in ("0-0.26", "0-0.34"):
        pins[f"book/3 {band}"] = pins[f"book/1 {band}"]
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


def test_a_view_in_many_scans_is_one_question(pins_of: PinsOf) -> None:
    cut = Scan("cut", "maths", (BOOK[0], BOOK[2]))
    pins = pins_of(SCAN, cut)
    alone = questions([SCAN], pins)
    assert len(alone) == 3 * 3 + 2
    assert questions([SCAN, SCAN, cut], pins) == [*alone, ("book_1 0.5-1 + book_3 0.04-0.54", CARRIES_ON)]


def test_two_views_that_look_the_same_are_one_question(pins_of: PinsOf) -> None:
    pins = pins_of(SCAN)
    pins["book/2 0-1"] = pins["book/1 0-1"]
    assert len(questions([SCAN], pins)) == 3 * 3 + 2 - 1


def test_a_damaged_page_is_asked_about_anew(pins_of: PinsOf) -> None:
    blurred = Scan("blurred", "maths", (Sheet("book", 1, Damage.BLURRED), *BOOK[1:]))
    pins = pins_of(SCAN, blurred)
    # Its number, its top, the whole page, and the join with the next page.
    assert len(questions([SCAN, blurred], pins)) - len(questions([SCAN], pins)) == 4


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


def test_the_time_left_follows_the_pace_so_far(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = iter([0, 4, 6, 9])
    monkeypatch.setattr("pagereader.application.book_check.monotonic", lambda: next(clock))
    left: list[float] = []
    ask_all(
        [("a", NUMBER), ("b", NUMBER), ("c", NUMBER)], Scripted(), lambda _, seconds: left.append(seconds)
    )
    assert left == [8, 3, 0]


def test_the_hand_of_each_page_is_compared_with_its_book(pins_of: PinsOf) -> None:
    six = Scan("six", "maths", tuple(Sheet("book", page) for page in range(1, 7)))
    pins = pins_of(six)
    for page in range(1, 7):
        shares = bytearray(PAIRS)
        shares[0 if page != 4 else 9], shares[20 + page] = 200, 20
        key = f"book/{page} 0-1"
        pins[key] = replace(pins[key], hand=Hand(shares.hex(), 50_000))
    told = [reading.strangeness or 0 for reading in read_scan(six, pins, Scripted())]
    assert max(told) == told[3] > 2


def test_every_undamaged_page_of_the_books_has_its_hand_pinned() -> None:
    whole = [pin for key, pin in load_pins(RECORDED).items() if key.endswith(" 0-1") and "+" not in key]
    assert len(whole) == 454
    assert all(pin.hand for pin in whole)


def test_unused_pages_at_the_end_are_neither_unreadable_nor_repeated(pins_of: PinsOf) -> None:
    """Both look the same, nothing carries on into them, and a reader calls them not readable."""
    pins = pins_of(SCAN)
    for page in (2, 3):
        pins[f"book/{page} 0-1"] = replace(pins["book/2 0-1"], hand=NOTHING)
    said = read_scan(SCAN, pins, Scripted(carries=("No", 0.9), readable=("No", 0.9)))
    assert [(r.readable, r.repeats, r.carries_on) for r in said[1:]] == [(None, None, None)] * 2
    assert said[0].readable is False
