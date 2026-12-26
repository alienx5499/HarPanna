from collections.abc import Sequence
from dataclasses import replace
from threading import Barrier

import pytest

from pagereader.application.book_check import questions, shown
from pagereader.application.checking import check_scan
from pagereader.application.new_book import draw_book, outcome, scanned, to_ask
from pagereader.domain.books import CheckedScan, Fault, Finding, Reading, Scan, Sheet
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Picture, Region, picture_key
from pagereader.domain.questions import KIND, NUMBER, READABLE
from tests.stand_ins import StandIn, look_of

NUMBERED = Reading(1, number=3, readable=True)


def drawn(regions: Sequence[Region]) -> Picture:
    """A picture named by what it shows."""
    return Picture(picture_key(regions), b"", look_of(regions[-1].page))


def suspicious() -> StandIn:
    """Has a bad answer to everything, so any question about empty paper would hold the book."""
    return StandIn(lambda _, question: {NUMBER: "90", READABLE: "No", KIND: "writing"}[question])


def test_every_page_of_the_file_is_one_place() -> None:
    assert scanned("scan", 3) == Scan("scan", "new", (Sheet("scan", 1), Sheet("scan", 2), Sheet("scan", 3)))


def test_a_book_with_something_on_every_page_is_asked_the_questions_of_the_evaluation() -> None:
    kept: list[Picture] = []
    scan = scanned("scan", 3)
    pins = draw_book(scan, drawn, kept.append)
    first, _ = to_ask(scan, pins)
    assert first(suspicious()) == questions([scan], pins)
    assert {picture.sha256 for picture in kept} == {picture_key(view.regions) for view in shown([scan])}


def test_eight_pictures_are_drawn_at_once_and_kept_in_the_order_of_the_book() -> None:
    together = Barrier(8, timeout=5)  # fails when fewer than eight are drawn at the same time

    def draw(regions: Sequence[Region]) -> Picture:
        together.wait()
        return drawn(regions)

    kept: list[Picture] = []
    scan = scanned("scan", 8)
    wanted = [picture_key(regions) for regions in dict.fromkeys(view.regions for view in shown([scan]))]
    assert len(wanted) % 8 == 0
    assert list(draw_book(scan, draw, kept.append)) == wanted == [picture.sha256 for picture in kept]


def test_nothing_is_asked_about_empty_paper_and_it_is_no_proof() -> None:
    """Nothing is on the last two pages."""

    def draw(regions: Sequence[Region]) -> Picture | None:
        return None if regions[-1].page > 2 else drawn(regions)

    kept: list[Picture] = []
    scan, reader = scanned("scan", 4), suspicious()
    pins = draw_book(scan, draw, kept.append)
    wanted = [each for questions in to_ask(scan, pins) for each in questions(suspicious())]
    assert (len(wanted), len(kept)) == (2 * 3, 2 * 3)
    checked = check_scan(scan, pins, reader)
    assert set(reader.asked) == set(wanted)
    nothing = Reading(3, number=None, readable=None)
    assert checked.readings[2:] == (nothing, replace(nothing, place=4))
    assert {place for finding in checked.findings for place in finding.places} == {1, 2}
    assert "Little or nothing is written on pages 3, 4." in outcome(checked, pins)


def test_a_page_that_is_there_twice_is_still_found_beside_empty_ones() -> None:
    def draw(regions: Sequence[Region]) -> Picture | None:
        if regions[-1].page == 1:
            return None
        first = drawn([Region("scan", 2)])
        return Picture(picture_key(regions), b"", first.look)

    scan = scanned("scan", 3)
    checked = check_scan(scan, draw_book(scan, draw, lambda _: None), suspicious())
    assert [reading.repeats for reading in checked.readings] == [None, None, 2]


def test_a_file_with_only_empty_paper_is_never_a_good_book() -> None:
    scan = scanned("scan", 2)
    with pytest.raises(CannotContinue, match="nothing on any page of scan"):
        to_ask(scan, draw_book(scan, lambda _: None, lambda _: None))


def test_every_page_that_cannot_be_drawn_is_named() -> None:
    def draw(regions: Sequence[Region]) -> Picture:
        if regions[0].band == (0, 1):
            raise CannotContinue(f"page {regions[0].page} is damaged")
        return drawn(regions)

    with pytest.raises(CannotContinue, match=r"(?s)2 of 6 failed.*page 1 is damaged.*page 2 is damaged"):
        draw_book(scanned("scan", 2), draw, lambda _: None)


def said(*findings: Finding, number: int | None = 3) -> str:
    scan = scanned("scan", 1)
    reading = Reading(1, number, readable=True)
    pins = draw_book(scan, drawn, lambda _: None)
    return " ".join(outcome(CheckedScan(scan, (reading,), findings), pins))


def test_a_good_book_is_one_sentence() -> None:
    assert said() == "This book can go to a marker."


def test_a_held_book_names_every_place_and_reason_in_one_line() -> None:
    line = said(Finding(4, Fault.MISSING, "The number jumps."), Finding(9, Fault.UNREADABLE, "Look."))
    assert line == (
        "Hold this book. Page 4: a page is missing here. The number jumps. "
        "Page 9: blurred or not the right way up. Look."
    )


def test_a_book_without_any_page_number_is_not_passed_without_a_word() -> None:
    assert said(number=None) == (
        "This book can go to a marker. "
        "No page number was read, so a missing page or one from another book would not be found."
    )
