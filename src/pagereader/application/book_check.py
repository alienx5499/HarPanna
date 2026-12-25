"""Reads a scanned book place by place: asks about each view and keeps what the answers mean."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from functools import cache
from time import monotonic

from ..domain.answers import Answer, Question
from ..domain.books import Reading, Scan
from ..domain.handwriting import strangeness
from ..domain.pages import Pin, likeness
from ..domain.questions import View, page_number, views, yes_or_no
from .preparation import attempt_all, pinned
from .readers import Reader

NEARLY_THE_SAME = 0.92
"""Different pages reach 0.908 at most. At 0.92, 2 of 454 mild rescans are missed, at 0.95 it was 49."""

_likeness = cache(likeness)
"""The same two pages are compared again in every scan of their book."""


def shown(scans: Iterable[Scan]) -> list[View]:
    """Everything that is asked about. A page that is in many scans comes up many times."""
    return [view for scan in scans for place in views(scan) for view in place]


def questions(scans: Iterable[Scan], pins: Mapping[str, Pin]) -> list[tuple[str, Question]]:
    """Each different picture with its question, once. Nothing is asked about empty paper."""
    pictures = [(pinned(view.regions, pins), view.question) for view in shown(scans)]
    return list(dict.fromkeys((pin.sha256, question) for pin, question in pictures if not pin.empty))


def ask_all(
    wanted: Sequence[tuple[str, Question]], reader: Reader, tell: Callable[[int, float], None]
) -> None:
    """Ask everything, also after a failure. `tell` gets how many are done and the seconds still to go."""
    start = monotonic()

    def ask(numbered: tuple[int, tuple[str, Question]]) -> None:
        done, (picture, question) = numbered
        try:
            reader.ask(picture, question)
        finally:
            tell(done, (monotonic() - start) / done * (len(wanted) - done))

    attempt_all(list(enumerate(wanted, start=1)), ask)


def read_scan(scan: Scan, pins: Mapping[str, Pin], reader: Reader) -> tuple[Reading, ...]:
    """What the reader says about every place. An empty page is no copy of another empty page."""

    def told[T](view: View, meaning: Callable[[Answer], T | None]) -> T | None:
        pin = pinned(view.regions, pins)
        return None if pin.empty else meaning(reader.ask(pin.sha256, view.question))

    asked = views(scan)
    pages = [pinned(place.readable.regions, pins) for place in asked]
    looks = [page.look for page in pages]
    strange = strangeness([page.hand for page in pages])
    return tuple(
        Reading(
            place=index + 1,
            number=told(place.number, page_number),
            readable=told(place.readable, yes_or_no),
            repeats=_place_of_twin(looks[index], looks[:index]),
            strangeness=strange[index],
        )
        for index, place in enumerate(asked)
    )


def _place_of_twin(look: str, earlier: Sequence[str]) -> int | None:
    """A page without writing is no copy of another one."""
    alike = [
        (_likeness(look, other), place) for place, other in enumerate(earlier, start=1) if look and other
    ]
    best = max(alike, default=(0, 0))
    return best[1] if best[0] >= NEARLY_THE_SAME else None
