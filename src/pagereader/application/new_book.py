"""Checks one new book from the scanner with the questions, the reading and the rules of the evaluation."""

from collections.abc import Callable, Mapping, Sequence
from functools import partial

from ..domain.answers import Question
from ..domain.books import CheckedScan, Scan, Sheet
from ..domain.checks import check
from ..domain.errors import CannotContinue
from ..domain.pages import Picture, Pin, Region
from ..domain.questions import views
from .book_check import questions, read_scan, shown
from .preparation import attempt_all, pinned, prepare_picture
from .readers import Reader


def scanned(name: str, pages: int) -> Scan:
    """The book as the scanner gave it: each page of the file is one place."""
    return Scan(name, "new", tuple(Sheet(name, page) for page in range(1, pages + 1)))


def draw_book(
    scan: Scan, draw: Callable[[Sequence[Region]], Picture | None], keep: Callable[[Picture], None]
) -> dict[str, Pin]:
    """Draw and keep everything a reader is asked about. `draw` gives None where the paper is empty."""
    pins: dict[str, Pin] = {}
    prepare = partial(prepare_picture, pins=pins, kept=(), draw=draw, keep=keep, renew=False)
    attempt_all([view.regions for view in shown([scan])], prepare)
    return pins


def to_ask(scan: Scan, pins: Mapping[str, Pin]) -> list[tuple[str, Question]]:
    """The questions of the evaluation."""
    wanted = questions([scan], pins)
    if not wanted:
        raise CannotContinue(
            f"There is nothing on any page of {scan.id}. Was the wrong side of the paper scanned?"
        )
    return wanted


def check_new(scan: Scan, pins: Mapping[str, Pin], reader: Reader) -> CheckedScan:
    readings = read_scan(scan, pins, reader)
    return CheckedScan(scan, readings, check(readings))


def outcome(checked: CheckedScan, pins: Mapping[str, Pin]) -> str:
    """One line for the clerk: can the book go to a marker, and if not, where to look and why."""
    said = ["Hold this book." if checked.findings else "This book can go to a marker."]
    said += [f"Place {each.place}, {each.fault.shown}: {each.reason}" for each in checked.findings]
    return " ".join([*said, *notes(checked, pins)])


def notes(checked: CheckedScan, pins: Mapping[str, Pin]) -> list[str]:
    """What the check could not look at, so that nobody trusts it with more than it saw."""
    said = []
    if empty := _empty_places(checked.scan, pins):
        said.append(f"Nothing is written at place {', '.join(map(str, empty))}.")
    if all(reading.number is None for reading in checked.readings):
        said.append("No page number was read, so a missing page or one from another book would not be found.")
    return said


def _empty_places(scan: Scan, pins: Mapping[str, Pin]) -> list[int]:
    whole_pages = [pinned(place.readable.regions, pins) for place in views(scan)]
    return [place for place, page in enumerate(whole_pages, start=1) if page.empty]
