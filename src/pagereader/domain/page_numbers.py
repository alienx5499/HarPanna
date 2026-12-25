"""What the printed page numbers of a book say about its pages, when some are misread or not there."""

from collections.abc import Collection, Sequence
from itertools import pairwise
from typing import NamedTuple

from .books import Reading

COVER_PAGES = 2
"""The cover pages are numbered but not scanned, so a whole book starts at page 3 or before."""
GRAPH_PAGES = 4
"""A graph sheet is one picture in the scan, but the printed numbers count it as four pages."""
ODD, LOST, ONE_LOST = 2, 3, 1
"""What an explanation costs. One odd thing, a misread or a graph sheet, is likelier than lost pages.
Two odd things are not. A number that is just one too high for the page beside it is rarely a misread."""


class Numbered(NamedTuple):
    """A place where a page number was read."""

    place: int
    number: int
    unread: int = 0
    """How many places before it have no number."""
    copies: int = 0
    """How many places before it hold a page that is in the book a second time."""


START = Numbered(place=0, number=0)


def follows(before: Numbered, after: Numbered) -> bool:
    """Whether the number goes up by no more than the places between. A page may have none."""
    return 0 < after.number - before.number <= after.place - before.place


def numbered(readings: Sequence[Reading], copies: Collection[int] = ()) -> list[Numbered]:
    """The places with a number. A copy takes up a place but is no page of its own, so it is left out."""
    numbers: list[Numbered] = []
    unread = doubled = 0
    for reading in readings:
        if reading.place in copies:
            doubled += 1
        elif reading.number is None:
            unread += 1
        else:
            numbers.append(Numbered(reading.place, reading.number, unread, doubled))
    return numbers


def odd_steps(readings: Sequence[Reading]) -> list[tuple[Numbered, Numbered]]:
    """Where the numbers go back, or go ahead of the pages, whether or not `check` explains it.

    Near the first and the last page a lost page looks like a misread number, so `check` lets it pass.
    """
    numbers = numbered(readings)
    # A number between two that follow each other is in line with them, or was misread. Neither is odd.
    kept = [
        each
        for i, each in enumerate(numbers)
        if not 0 < i < len(numbers) - 1 or not follows(numbers[i - 1], numbers[i + 1])
    ]
    return [(before, after) for before, after in pairwise(kept) if not follows(before, after)]


def likeliest_line(numbers: Sequence[Numbered]) -> tuple[Numbered, ...]:
    """The numbers left when the whole book is explained at the lowest cost. The others are out of place."""
    best: list[tuple[int, tuple[Numbered, ...]]] = [(0, (START,))]
    for index, number in enumerate(numbers):
        ways = [
            (cost + ODD * (index - end) + _cost(line[-1], number), (*line, number))
            for end, (cost, line) in enumerate(best)
        ]
        best.append(min(ways, key=_simplest))
    ends = [(cost + ODD * (len(numbers) - end), line) for end, (cost, line) in enumerate(best)]
    return min(ends, key=_simplest)[1]


def _simplest(way: tuple[int, tuple[Numbered, ...]]) -> tuple[int, int]:
    """The lowest cost first, then the most numbers believed."""
    cost, line = way
    return cost, -len(line)


def _cost(before: Numbered, after: Numbered) -> int:
    if before != START and not _between(before, after) and after.number - before.number == 2:
        return ONE_LOST
    if lost(before, after):
        return LOST
    if follows(before, after):
        return 0
    # An extra booklet is one odd thing too, or it would excuse any low number that was misread.
    return ODD if after.number <= before.number else ODD * _graphs(before, after)


def _between(before: Numbered, after: Numbered) -> int:
    """How many different pages there are between two numbers."""
    return after.place - before.place - 1 - (after.copies - before.copies)


def lost(before: Numbered, after: Numbered) -> int:
    """How many pages at least are lost between two numbers, when a whole book cannot explain them."""
    between = _between(before, after)
    if before == START:
        return max(0, after.number - 1 - COVER_PAGES - between)
    if after.number <= before.number:
        return max(0, after.number - 1 - between)  # An extra booklet starts again at 1.
    graphs = _graphs(before, after)
    # Every other page between them takes one number, or none if it is a map or was scanned twice.
    return max(0, after.number - before.number - 1 - GRAPH_PAGES * graphs - (between - graphs))


def _graphs(before: Numbered, after: Numbered) -> int:
    """How many of the unread places between two numbers can be graph sheets."""
    return min(after.unread - before.unread, max(0, after.number - before.number - 1) // GRAPH_PAGES)
