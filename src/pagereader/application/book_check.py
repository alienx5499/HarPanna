"""Reads a scanned book place by place: asks about each view and keeps what the answers mean."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from functools import cache
from time import monotonic

from ..domain.answers import Answer, Question
from ..domain.books import Reading, Scan
from ..domain.pages import Pin, likeness
from ..domain.questions import View, page_number, views, yes_or_no
from .evaluation import pinned
from .preparation import attempt_all
from .readers import Reader

NEARLY_THE_SAME = 0.95
"""In the 2018 books the one page that was scanned twice scores 0.995. Two different pages reach 0.908."""

_likeness = cache(likeness)
"""The same two pages are compared again in every scan of their book."""


def questions(scans: Iterable[Scan], pins: Mapping[str, Pin]) -> list[tuple[str, Question]]:
    """Each different picture with its question, once, however many scans show it."""
    seen = dict.fromkeys(view for scan in scans for place in views(scan) for view in place)
    return list(dict.fromkeys((pinned(view.regions, pins).sha256, view.question) for view in seen))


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


def read_scan(scan: Scan, pins: Mapping[str, Pin], reader: Reader, least_sure: float) -> tuple[Reading, ...]:
    """What the reader says about every place. A yes that is less sure than `least_sure` does not count."""

    def ask(view: View) -> Answer:
        return reader.ask(pinned(view.regions, pins).sha256, view.question)

    readings: list[Reading] = []
    looks: list[str] = []
    for place, shown in enumerate(views(scan), start=1):
        look = pinned(shown.readable.regions, pins).look
        readings.append(
            Reading(
                place=place,
                number=page_number(ask(shown.number)),
                starts_answer=yes_or_no(ask(shown.starts_answer), least_sure),
                carries_on=yes_or_no(ask(shown.carries_on), least_sure) if shown.carries_on else None,
                # Only a clear "no" sends a page to a person. "Could not tell" is no proof.
                readable=yes_or_no(ask(shown.readable), least_sure) is not False,
                repeats=_place_of_twin(look, looks),
            )
        )
        looks.append(look)
    return tuple(readings)


def _place_of_twin(look: str, earlier: Sequence[str]) -> int | None:
    alike = [(_likeness(look, other), place) for place, other in enumerate(earlier, start=1)]
    best = max(alike, default=(0, 0))
    return best[1] if best[0] >= NEARLY_THE_SAME else None
