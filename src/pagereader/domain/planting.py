"""Known bad books, made from published ones whose page numbers were read beforehand."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from random import Random

from .books import Fault, Known, Scan, Sheet
from .errors import CannotContinue
from .pages import Damage

APART = 3
"""Closer than this many places to a real fault, nobody could say which of the two was found."""


class Kind(StrEnum):
    WRITTEN = "written"
    GRAPH = "graph"
    MAP = "map"
    COVER = "booklet cover"
    EMPTY = "empty"


@dataclass(frozen=True)
class KnownPage:
    """What is on a page. The number is None where the scan shows none that can be read."""

    number: int | None
    kind: Kind


@dataclass(frozen=True)
class KnownBook:
    """A published book with all its pages in order, and the faults it already had."""

    document: str
    group: str
    pages: tuple[KnownPage, ...]
    real_faults: tuple[Known, ...] = ()


def plant(books: Sequence[KnownBook], seed: int) -> list[Scan]:
    """Every book as it was published, then two scans of it with each fault.

    Only written pages are touched, and never the first or the last: a scan cannot show that its end is gone.
    """
    return [scan for book in books for scan in _scans(book, books, Random(f"{seed} {book.document}"))]


def _scans(book: KnownBook, books: Sequence[KnownBook], random: Random) -> Iterator[Scan]:
    sheets = tuple(Sheet(book.document, page) for page in range(1, len(book.pages) + 1))
    places = _places(book)

    def enough[Choice](choices: list[Choice], least: int = 2) -> list[Choice]:
        if len(choices) < least:
            raise CannotContinue(f"{book.document} has too few pages to plant every fault in. Leave it out.")
        return choices

    def two(choices: list[int]) -> list[int]:
        return random.sample(enough(choices), 2)

    def planted(name: str, fault: Fault, shows: int, place: int, *instead: Sheet) -> Scan:
        changed = (*sheets[: place - 1], *instead, *sheets[place:])
        return Scan(f"{book.document}-{name}", book.group, changed, (Known(fault, shows),))

    yield Scan(book.document, book.group, sheets, book.real_faults)

    for count, place in enumerate(two(places), start=1):
        yield planted(f"missing-{count}", Fault.MISSING, place, place)

    place = random.choice(places)
    yield planted("repeated-next", Fault.REPEATED, place + 1, place, sheets[place - 1], sheets[place - 1])
    first, later = random.choice(enough([(a, b) for a in places for b in places if b > a + 1], least=1))
    yield planted("repeated-later", Fault.REPEATED, later, later, sheets[first - 1])

    strangers = {place: _same_number(book, place, books) for place in places}
    for count, place in enumerate(two([place for place in places if strangers[place]]), start=1):
        yield planted(f"foreign-{count}", Fault.FOREIGN, place, place, random.choice(strangers[place]))

    for damage, place in zip(Damage, two(places), strict=True):
        spoiled = replace(sheets[place - 1], damage=damage)
        yield planted(damage.value, Fault.UNREADABLE, place, place, spoiled)

    # Drawn last, so the scans above stay the same for a seed that was used before.
    for count, place in enumerate(two([place for place in places if place + 1 in places]), start=1):
        changed = (*sheets[: place - 1], sheets[place], sheets[place - 1], *sheets[place + 1 :])
        yield Scan(
            f"{book.document}-swapped-{count}", book.group, changed, (Known(Fault.SWAPPED, place + 1),)
        )


def _places(book: KnownBook) -> list[int]:
    return [
        place
        for place, page in enumerate(book.pages, start=1)
        if 1 < place < len(book.pages)
        and page.kind is Kind.WRITTEN
        and all(abs(place - real.place) > APART for real in book.real_faults)
    ]


def _same_number(book: KnownBook, place: int, books: Sequence[KnownBook]) -> list[Sheet]:
    """Pages of other students in the same subject group that carry the same printed number."""
    page = book.pages[place - 1]
    return [
        Sheet(other.document, number)
        for other in books
        if other.group == book.group and other.document != book.document
        for number, candidate in enumerate(other.pages, start=1)
        if candidate == page and page.number is not None
    ]
