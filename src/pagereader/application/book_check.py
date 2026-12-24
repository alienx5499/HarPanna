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
    """Each different picture with its question, once, however many scans show it."""
    return list(dict.fromkeys((pinned(view.regions, pins).sha256, view.question) for view in shown(scans)))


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
    """What the reader says about every place."""

    def ask(view: View) -> Answer:
        return reader.ask(pinned(view.regions, pins).sha256, view.question)

    readings: list[Reading] = []
    looks: list[str] = []
    asked_about = views(scan)
    whole_pages = [pinned(asked.readable.regions, pins) for asked in asked_about]
    strange = strangeness([page.hand for page in whole_pages])
    for place, asked in enumerate(asked_about, start=1):
        look = whole_pages[place - 1].look
        readings.append(
            Reading(
                place=place,
                number=page_number(ask(asked.number)),
                starts_answer=yes_or_no(ask(asked.starts_answer)),
                carries_on=yes_or_no(ask(asked.carries_on)) if asked.carries_on else None,
                readable=yes_or_no(ask(asked.readable)),
                repeats=_place_of_twin(look, looks),
                strangeness=strange[place - 1],
            )
        )
        looks.append(look)
    return tuple(readings)


def _place_of_twin(look: str, earlier: Sequence[str]) -> int | None:
    alike = [(_likeness(look, other), place) for place, other in enumerate(earlier, start=1)]
    best = max(alike, default=(0, 0))
    return best[1] if best[0] >= NEARLY_THE_SAME else None
