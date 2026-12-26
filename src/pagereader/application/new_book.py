"""What only a new book from the scanner needs before and after it is checked like one of the evaluation."""

from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from ..domain.books import CheckedScan, Scan, Sheet
from ..domain.errors import CannotContinue
from ..domain.pages import Picture, Pin, Region
from ..domain.questions import views
from .book_check import Round, questions, rounds, shown
from .preparation import attempt_all, pinned, prepare_picture

AT_ONCE = 4
"""Pages drawn at the same time."""


def scanned(name: str, pages: int) -> Scan:
    """The book as the scanner gave it: each page of the file is one place."""
    return Scan(name, "new", tuple(Sheet(name, page) for page in range(1, pages + 1)))


def draw_book(
    scan: Scan, draw: Callable[[Sequence[Region]], Picture | None], keep: Callable[[Picture], None]
) -> dict[str, Pin]:
    """Draw and keep everything a reader is asked about. `draw` gives None where the paper is empty."""
    pins: dict[str, Pin] = {}
    wanted = list(dict.fromkeys(view.regions for view in shown([scan])))
    with ThreadPoolExecutor(AT_ONCE) as pool:
        drawn = {regions: pool.submit(draw, regions) for regions in wanted}

        def finished(regions: Sequence[Region]) -> Picture | None:
            return drawn.pop(tuple(regions)).result()  # taken out, so a kept picture leaves the memory

        try:
            attempt_all(
                wanted,
                partial(prepare_picture, pins=pins, kept=(), draw=finished, keep=keep, renew=False),
            )
        finally:
            pool.shutdown(cancel_futures=True)  # after Ctrl-C nothing new is started
    return pins


def to_ask(scan: Scan, pins: Mapping[str, Pin]) -> list[Round]:
    """The questions of the evaluation."""
    if not questions([scan], pins):
        raise CannotContinue(
            f"There is nothing on any page of {scan.id}. Was the wrong side of the paper scanned?"
        )
    return rounds([scan], pins)


def outcome(checked: CheckedScan, pins: Mapping[str, Pin]) -> str:
    """One line for the clerk: can the book go to a marker, and if not, where to look and why."""
    said = ["Hold this book." if checked.findings else "This book can go to a marker."]
    said += [f"{each.where.capitalize()}, {each.fault.shown}: {each.reason}" for each in checked.findings]
    return " ".join([*said, *notes(checked, pins)])


def notes(checked: CheckedScan, pins: Mapping[str, Pin]) -> list[str]:
    """What the check could not look at, so that nobody trusts it with more than it saw."""
    said = []
    if empty := _empty_places(checked.scan, pins):
        said.append(f"Little or nothing is written at place {', '.join(map(str, empty))}.")
    if all(reading.number is None for reading in checked.readings):
        said.append("No page number was read, so a missing page or one from another book would not be found.")
    return said


def _empty_places(scan: Scan, pins: Mapping[str, Pin]) -> list[int]:
    whole_pages = [pinned(place.readable.regions, pins) for place in views(scan)]
    return [place for place, page in enumerate(whole_pages, start=1) if page.empty]
