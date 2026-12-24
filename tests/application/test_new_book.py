from collections.abc import Sequence
from dataclasses import replace

import pytest

from pagereader.application.book_check import questions
from pagereader.application.new_book import check_new, draw_book, outcome, scanned, to_ask
from pagereader.domain.answers import Answer, Question, Token
from pagereader.domain.books import CheckedScan, Fault, Finding, Reading, Scan, Sheet
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import LOOK_HEIGHT, LOOK_WIDTH, Picture, Region, picture_key
from pagereader.domain.questions import CARRIES_ON, NUMBER, READABLE, STARTS_ANSWER

NUMBERED = Reading(1, number=3, starts_answer=False, carries_on=None, readable=True)


def drawn(regions: Sequence[Region]) -> Picture:
    """A picture named by what it shows. Pages differ in how far apart their lines are."""
    page = regions[-1].page
    look = "".join(("1" if row % (page + 3) == 0 else "e") * LOOK_WIDTH for row in range(LOOK_HEIGHT))
    return Picture(picture_key(regions), b"", look)


class Suspicious:
    """Has a bad answer to everything, so any question about empty paper would hold the book."""

    identity = "suspicious"

    def __init__(self) -> None:
        self.asked: list[tuple[str, Question]] = []

    def ask(self, picture: str, question: Question) -> Answer:
        self.asked.append((picture, question))
        text = {NUMBER: "90", STARTS_ANSWER: "No", CARRIES_ON: "No", READABLE: "No"}[question]
        return Answer(text, (Token(text, 0.9),), seconds=1, stopped=True)


def test_every_page_of_the_file_is_one_place() -> None:
    assert scanned("scan", 3) == Scan("scan", "new", (Sheet("scan", 1), Sheet("scan", 2), Sheet("scan", 3)))


def test_a_book_with_something_on_every_page_is_asked_the_questions_of_the_evaluation() -> None:
    kept: list[Picture] = []
    scan = scanned("scan", 3)
    pins = draw_book(scan, drawn, kept.append)
    assert to_ask(scan, pins) == questions([scan], pins)
    assert {picture for picture, _ in to_ask(scan, pins)} == {picture.sha256 for picture in kept}


def test_nothing_is_asked_about_empty_paper_and_it_is_no_proof() -> None:
    """The writing ends in the upper half of page 2, and nothing is on the last two pages."""

    def draw(regions: Sequence[Region]) -> Picture | None:
        empty = any(r.page > 2 or (r.page == 2 and r.band[0] == 0.5) for r in regions)
        return None if empty else drawn(regions)

    kept: list[Picture] = []
    scan, reader = scanned("scan", 4), Suspicious()
    pins = draw_book(scan, draw, kept.append)
    assert len(to_ask(scan, pins)) == len(kept) == 3 + 4
    checked = check_new(scan, pins, reader)
    assert set(reader.asked) == set(to_ask(scan, pins, reader))
    nothing = Reading(3, number=None, starts_answer=None, carries_on=None, readable=None, repeats=None)
    assert checked.readings[2:] == (nothing, replace(nothing, place=4))
    assert {finding.place for finding in checked.findings} == {1, 2}
    assert "Nothing is written at place 3, 4." in outcome(checked, pins)


def test_a_page_that_is_there_twice_is_still_found_beside_empty_ones() -> None:
    def draw(regions: Sequence[Region]) -> Picture | None:
        if regions[-1].page == 1:
            return None
        first = drawn([Region("scan", 2)])
        return Picture(picture_key(regions), b"", first.look)

    scan = scanned("scan", 3)
    checked = check_new(scan, draw_book(scan, draw, lambda _: None), Suspicious())
    assert [reading.repeats for reading in checked.readings] == [None, None, 2]


def test_a_file_with_only_empty_paper_is_never_a_good_book() -> None:
    scan = scanned("scan", 2)
    with pytest.raises(CannotContinue, match="nothing on any page of scan"):
        to_ask(scan, draw_book(scan, lambda _: None, lambda _: None))


def test_every_page_that_cannot_be_drawn_is_named() -> None:
    def draw(regions: Sequence[Region]) -> Picture:
        if len(regions) == 1 and regions[0].band == (0, 1):
            raise CannotContinue(f"page {regions[0].page} is damaged")
        return drawn(regions)

    with pytest.raises(CannotContinue, match=r"(?s)2 of 7 failed.*page 1 is damaged.*page 2 is damaged"):
        draw_book(scanned("scan", 2), draw, lambda _: None)


def said(*findings: Finding, number: int | None = 3) -> str:
    scan = scanned("scan", 1)
    reading = Reading(1, number, starts_answer=None, carries_on=None, readable=True)
    pins = draw_book(scan, drawn, lambda _: None)
    return outcome(CheckedScan(scan, (reading,), findings), pins)


def test_a_good_book_is_one_sentence() -> None:
    assert said() == "This book can go to a marker."


def test_a_held_book_names_every_place_and_reason_in_one_line() -> None:
    line = said(Finding(4, Fault.MISSING, "The number jumps."), Finding(9, Fault.UNREADABLE, "Look."))
    assert line == (
        "Hold this book. Place 4, page missing: The number jumps. "
        "Place 9, page blurred or not the right way up: Look."
    )


def test_a_book_without_any_page_number_is_not_passed_without_a_word() -> None:
    assert said(number=None) == (
        "This book can go to a marker. "
        "No page number was read, so a missing page or one from another book would not be found."
    )
