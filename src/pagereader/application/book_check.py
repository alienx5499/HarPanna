"""Reads a scanned book place by place: asks about each view and keeps what the answers mean."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from functools import cache, partial
from time import monotonic

from ..domain.answers import Answer, Question
from ..domain.books import Reading, Scan
from ..domain.handwriting import strangeness
from ..domain.pages import Pin, likeness
from ..domain.questions import (
    PlaceViews,
    View,
    has_no_answer,
    in_doubt,
    is_empty,
    page_number,
    views,
    yes_or_no,
)
from .preparation import attempt_all, pinned
from .readers import Reader

NEARLY_THE_SAME = 0.92
"""Different pages of the 60 building books reach 0.912 at most. At 0.92, 3 of 300 mild rescans are missed."""

type Asked = list[tuple[str, Question]]
"""Pictures by their hash, each with its question."""
type Round = Callable[[Reader], Asked]
"""What to ask, given a reader that has answered everything of the rounds before."""

_likeness = cache(likeness)
"""The same two pages are compared again in every scan of their book."""


def shown(scans: Iterable[Scan]) -> list[View]:
    """Everything that can be asked about. A page that is in many scans comes up many times."""
    return [view for scan in scans for place in views(scan) for view in place]


def questions(scans: Iterable[Scan], pins: Mapping[str, Pin]) -> Asked:
    """What is asked about every page."""
    return _once(
        [view for scan in scans for each in views(scan) for view in (each.number, each.readable)], pins
    )


def rounds(scans: Sequence[Scan], pins: Mapping[str, Pin]) -> list[Round]:
    """The questions about every page, then the ones that only some of the answers call for."""

    def second(reader: Reader) -> Asked:
        return _once(
            [view for scan in scans for each in views(scan) for view in _doubts(each, pins, reader)], pins
        )

    return [lambda _: questions(scans, pins), second]


def _once(asked: Iterable[View], pins: Mapping[str, Pin]) -> Asked:
    """Each different picture with its question. Nothing is asked about empty paper."""
    pictures = [(pinned(view.regions, pins), view.question) for view in asked]
    return list(dict.fromkeys((pin.sha256, question) for pin, question in pictures if not pin.empty))


def _doubts(place: PlaceViews, pins: Mapping[str, Pin], reader: Reader) -> list[View]:
    if pinned(place.readable.regions, pins).empty:
        return []
    number = _told(place.number, page_number, pins, reader)
    return in_doubt(place, number, _told(place.readable, yes_or_no, pins, reader))


def _told[T](
    view: View, meaning: Callable[[Answer], T | None], pins: Mapping[str, Pin], reader: Reader
) -> T | None:
    pin = pinned(view.regions, pins)
    return None if pin.empty else meaning(reader.ask(pin.sha256, view.question))


def ask_all(wanted: Asked, reader: Reader, tell: Callable[[int, float], None]) -> None:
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
    """What the reader says about every place."""
    told = partial(_told, pins=pins, reader=reader)
    asked = views(scan)
    pages = [pinned(place.readable.regions, pins) for place in asked]
    looks = [page.look for page in pages]
    strange = strangeness([page.hand for page in pages])
    doubts = [_doubts(place, pins, reader) for place in asked]
    return tuple(
        Reading(
            place=index + 1,
            number=told(place.number, page_number),
            readable=told(place.readable, yes_or_no),
            repeats=_place_of_twin(looks[index], looks[:index]),
            strangeness=strange[index],
            sharp=pages[index].sharp,
            no_answer=place.kind in doubts[index] and bool(told(place.kind, has_no_answer)),
            empty=place.kind in doubts[index] and bool(told(place.kind, is_empty)),
            number_from_below=(
                told(place.number_from_below, page_number)
                if place.number_from_below in doubts[index]
                else None
            ),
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
