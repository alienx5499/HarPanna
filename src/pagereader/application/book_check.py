"""Reads a scanned book place by place: asks about each view and keeps what the answers mean."""

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache, partial
from itertools import chain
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
    is_graph,
    is_map,
    is_sure,
    page_number,
    views,
    views_of,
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

_likeness = cache(partial(likeness, least=NEARLY_THE_SAME))
"""The same two pages are compared again in every scan of their book."""

_strangeness = cache(strangeness)
"""Every reader is asked about the same scans, and the hands on them do not depend on the reader."""


def shown(scans: Iterable[Scan]) -> list[View]:
    """Everything that can be asked about."""
    return [view for place in _places(scans) for view in place]


def questions(scans: Iterable[Scan], pins: Mapping[str, Pin]) -> Asked:
    """What is asked about every page."""
    return _once([view for place in _places(scans) for view in (place.number, place.readable)], pins)


def rounds(scans: Sequence[Scan], pins: Mapping[str, Pin]) -> list[Round]:
    """The questions about every page, then the ones that only some of the answers call for."""

    def second(reader: Reader) -> Asked:
        doubts = [_doubts(place, pins, *_first_answers(place, pins, reader)) for place in _places(scans)]
        return _once(chain.from_iterable(doubts), pins)

    return [lambda _: questions(scans, pins), second]


def _places(scans: Iterable[Scan]) -> list[PlaceViews]:
    """What there is to ask about each different page. A page can be in many scans."""
    return [views_of(sheet) for sheet in dict.fromkeys(sheet for scan in scans for sheet in scan.sheets)]


def _once(asked: Iterable[View], pins: Mapping[str, Pin]) -> Asked:
    """Each different picture with its question. Nothing is asked about empty paper."""
    pictures = [(pinned(view.regions, pins), view.question) for view in asked]
    return list(dict.fromkeys((pin.sha256, question) for pin, question in pictures if not pin.empty))


def _first_answers(
    place: PlaceViews, pins: Mapping[str, Pin], reader: Reader
) -> tuple[int | None, bool | None]:
    """The page number, and whether the page is readable."""
    return _told(place.number, page_number, pins, reader), _told(place.readable, yes_or_no, pins, reader)


def _doubts(
    place: PlaceViews, pins: Mapping[str, Pin], number: int | None, readable: bool | None
) -> list[View]:
    return [] if pinned(place.readable.regions, pins).empty else in_doubt(place, number, readable)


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


@dataclass(frozen=True)
class Seen:
    """How far the reading of one place is."""

    place: int
    number: int | None
    """The printed page number, as soon as it is read."""
    waits: bool
    """Something about it is still to be asked."""


def seen_so_far(
    scan: Scan, pins: Mapping[str, Pin], reader: Reader, left: Collection[tuple[str, Question]]
) -> list[Seen]:
    """What is known about every place while the questions in `left` have no answer yet."""

    def waits(view: View) -> bool:
        return (pinned(view.regions, pins).sha256, view.question) in left

    return [
        Seen(
            index,
            number=None if waits(place.number) else _told(place.number, page_number, pins, reader),
            waits=any(map(waits, place)),
        )
        for index, place in enumerate(views(scan), start=1)
    ]


def read_scan(scan: Scan, pins: Mapping[str, Pin], reader: Reader) -> tuple[Reading, ...]:
    """What the reader says about every place."""
    told = partial(_told, pins=pins, reader=reader)
    places = views(scan)
    pages = [pinned(place.readable.regions, pins) for place in places]
    twins = _places_of_twins(tuple(page.look for page in pages))
    strange = _strangeness(tuple(page.hand for page in pages))
    readings = []
    for index, place in enumerate(places):
        number, readable = _first_answers(place, pins, reader)
        doubts = _doubts(place, pins, number, readable)
        kind = told(place.kind, lambda answer: answer) if place.kind in doubts else None
        readings.append(
            Reading(
                place=index + 1,
                number=number,
                readable=readable,
                repeats=twins[index],
                strangeness=strange[index],
                sharp=pages[index].sharp,
                unmarked=pages[index].unmarked,
                no_answer=kind is not None and has_no_answer(kind),
                may_be_empty=kind is not None and not is_sure(kind),
                empty=kind is not None and is_empty(kind),
                is_map=kind is not None and is_map(kind),
                is_graph=kind is not None and is_graph(kind),
                number_from_below=(
                    told(place.number_from_below, page_number) if place.number_from_below in doubts else None
                ),
            )
        )
    return tuple(readings)


@cache
def _places_of_twins(looks: tuple[str, ...]) -> tuple[int | None, ...]:
    """For each page, the earlier one it repeats. This does not depend on the reader either."""
    return tuple(_place_of_twin(look, looks[:index]) for index, look in enumerate(looks))


def _place_of_twin(look: str, earlier: Sequence[str]) -> int | None:
    """A page without writing is no copy of another one."""
    alike = [
        (_likeness(look, other), place) for place, other in enumerate(earlier, start=1) if look and other
    ]
    best = max(alike, default=(0, 0))
    return best[1] if best[0] >= NEARLY_THE_SAME else None
