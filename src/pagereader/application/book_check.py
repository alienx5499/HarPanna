"""Reads a scanned book place by place: asks about each view and keeps what the answers mean."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace
from functools import cache
from time import monotonic

from ..domain.answers import Answer, Question
from ..domain.books import Reading, Scan
from ..domain.checks import joins_to_ask
from ..domain.errors import CannotContinue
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


NOT_ASKED = Answer("", (), seconds=0, stopped=True)
"""Every question takes this as "could not tell": no proof about a page, and no reason to ask more."""


class _Listing:
    """Notes what is asked, and answers what it can."""

    def __init__(self, answered: Reader) -> None:
        self.identity = answered.identity
        self.asked: dict[tuple[str, Question], None] = {}
        self._answered = answered

    def ask(self, picture: str, question: Question) -> Answer:
        self.asked[picture, question] = None
        try:
            return self._answered.ask(picture, question)
        except CannotContinue:
            return NOT_ASKED


def questions(
    scans: Iterable[Scan], pins: Mapping[str, Pin], answered: Reader | None = None
) -> list[tuple[str, Question]]:
    """Each different picture with its question, once. With `answered`, only what those answers call for."""
    if answered is None:
        views_shown = shown(scans)
        return list(dict.fromkeys((pinned(view.regions, pins).sha256, view.question) for view in views_shown))
    listing = _Listing(answered)
    for scan in scans:
        read_scan(scan, pins, listing)
    return list(listing.asked)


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
    """What the reader says about every place. It is not asked what the rules cannot use.

    Empty paper has nothing to read or to carry on, and one empty page is no copy of another.
    """

    def ask(view: View) -> Answer:
        return reader.ask(pinned(view.regions, pins).sha256, view.question)

    asked = views(scan)
    whole_pages = [pinned(place.readable.regions, pins) for place in asked]
    looks = [page.look for page in whole_pages]
    strange = strangeness([page.hand for page in whole_pages])
    empty = [page.empty for page in whole_pages]
    readings = [
        Reading(
            place=index + 1,
            number=page_number(ask(place.number)),
            starts_answer=None,
            carries_on=None,
            readable=None if empty[index] else yes_or_no(ask(place.readable)),
            repeats=None if empty[index] else _place_of_twin(looks[index], looks[:index]),
            strangeness=strange[index],
        )
        for index, place in enumerate(asked)
    ]
    known: set[int] = set()
    while wanted := joins_to_ask(readings) - known:
        known |= wanted
        for index in (place - 1 for place in sorted(wanted)):
            join = asked[index].carries_on
            beside_empty = empty[index] or empty[index - 1]
            carries_on = yes_or_no(ask(join)) if join and not beside_empty else None
            # The rules use a new answer only to explain a break.
            starts_answer = yes_or_no(ask(asked[index].starts_answer)) if carries_on is False else None
            readings[index] = replace(readings[index], carries_on=carries_on, starts_answer=starts_answer)
    return tuple(readings)


def _place_of_twin(look: str, earlier: Sequence[str]) -> int | None:
    alike = [(_likeness(look, other), place) for place, other in enumerate(earlier, start=1)]
    best = max(alike, default=(0, 0))
    return best[1] if best[0] >= NEARLY_THE_SAME else None
