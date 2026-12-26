"""What the printed page numbers of a book say about its pages, when some are misread or not there."""

from collections.abc import Collection, Sequence
from dataclasses import replace
from itertools import pairwise, takewhile
from typing import NamedTuple

from .books import Reading

COVER_PAGES = 2
"""The cover pages are numbered but not scanned, so a whole book starts at page 3 or before."""
GRAPH_PAGES = 4
"""The printed numbers count a graph sheet as four pages, also where only one or two sides are scanned."""
SHEET_PAGES = 4
"""A booklet is made of folded sheets, so its number of pages is a multiple of this."""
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
    """How many places before it hold a page that takes no number: a loose map, or one that is there twice."""
    uncounted: int = 0
    """How many places before it hold a page that often has no number, like a map."""
    graphs: int = 0
    """How many of the unread places before it were seen to be graph paper."""
    graph_pairs: int = 0
    """How often two unread places before it lie side by side and can be both sides of a graph sheet."""


START = Numbered(place=0, number=0)
COVER = Numbered(place=1, number=1)


def follows(before: Numbered, after: Numbered) -> bool:
    """Whether the number goes up by no more than the number of places passed. Some pages have no number."""
    return 0 < after.number - before.number <= after.place - before.place


def with_cover(readings: Sequence[Reading]) -> list[Reading]:
    """A scanned cover is page 1, though no number is printed on it.

    If page 3 comes right after it, the empty back of the cover was not scanned, and nothing is missing.
    """
    if not readings or readings[0].strangeness is None or not readings[0].may_be_uncounted:
        return [*readings]
    first, *rest = readings
    if (first.number or 0) in range(1, COVER_PAGES + 2) or (rest and rest[0].number == COVER_PAGES + 1):
        return [*readings]
    return [replace(first, number=COVER.number), *rest]


def numbered(readings: Sequence[Reading], copies: Collection[int] = ()) -> list[Numbered]:
    """The places with a number. A copy takes up a place but is no page of its own, so it is left out."""
    numbers: list[Numbered] = []
    unread = doubled = uncounted = graphs = pairs = 0
    before = None
    for reading in readings:
        loose = reading.number is None and _is_loose(reading, before)
        if reading.place in copies or loose:
            doubled += 1
        elif reading.number is None:
            unread += 1
            graphs += reading.is_graph
            pairs += before is not None and _both_sides(before, reading)
        else:
            numbers.append(Numbered(reading.place, reading.number, unread, doubled, uncounted, graphs, pairs))
        uncounted += reading.may_be_uncounted and not loose and (reading.place, reading.number) != COVER[:2]
        before = reading
    return numbers


def _is_loose(page: Reading, before: Reading | None) -> bool:
    """Whether a page without a number is a loose map or the empty back of one."""
    return page.is_loose_map or (before is not None and before.is_loose_map and page.has_nothing)


def _both_sides(one: Reading, other: Reading) -> bool:
    """Whether the two can be one graph sheet. It is enough that graph paper was seen on one of them."""
    return (
        one.number is None and (one.is_graph or other.is_graph) and not (one.has_nothing or other.has_nothing)
    )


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
    """The numbers that fit the cheapest explanation of the whole book. The others are out of place."""
    return explained(numbers).believed


class _Way(NamedTuple):
    """The best way to explain the book up to one number. The least is the best: the lowest cost first,
    then the most numbers believed."""

    cost: int
    unbelieved: int
    """Minus how many numbers are believed."""
    before: int
    """The index of the number that is believed before this one."""


class Explained(NamedTuple):
    """The cheapest explanation of a whole book, and the steps to it."""

    cost: int
    believed: tuple[Numbered, ...]
    line: Sequence[Numbered]
    ways: Sequence[_Way]
    floors: Sequence[int]


def explained(numbers: Sequence[Numbered], similar: Explained | None = None) -> Explained:
    """The lowest cost at which the whole book can be explained, and the numbers that are then believed.

    The steps are not worked out again for as far as a similar book, if given, starts with the same numbers.
    """
    start = START
    if numbers and numbers[0][:2] == COVER[:2]:  # nothing before it can be lost
        start, numbers = numbers[0], numbers[1:]
    line = [start, *numbers]
    ways, floors = [_Way(0, -1, 0)], [0]
    if similar:
        same = sum(1 for _ in takewhile(lambda two: two[0] == two[1], zip(line, similar.line, strict=False)))
        if same:
            ways, floors = [*similar.ways[:same]], [*similar.floors[:same]]
    for index in range(len(ways), len(line)):
        ways.append(_simplest(ways, floors, line, line[index]))
        floors.append(min(floors[-1], ways[-1].cost - ODD * index))
    cost, _, last = _simplest(ways, floors, line, None)
    believed = [line[last]]
    while last:
        last = ways[last].before
        believed.append(line[last])
    return Explained(cost, tuple(reversed(believed)), line, ways, floors)


def _simplest(
    ways: Sequence[_Way], floors: Sequence[int], line: Sequence[Numbered], number: Numbered | None
) -> _Way:
    """The best way to the next number, or to the end of the book. All numbers skipped on it are odd.

    A floor is the least that any way up to there costs, less what it would cost if every number were odd.
    """
    best = None
    all_odd = ODD * (len(ways) - 1)
    for before in reversed(range(len(ways))):
        if best and all_odd + floors[before] > best.cost:
            break  # from there or any number before it, skipping all the others costs more
        so_far = ways[before]
        cost = so_far.cost + all_odd - ODD * before
        if best and cost > best.cost:
            continue
        cost += _cost(line[before], number) if number else 0
        way = _Way(cost, so_far.unbelieved - 1, before)
        best = min(best, way) if best else way
    assert best
    return best


def _cost(before: Numbered, after: Numbered) -> int:
    between = _between(before, after)
    left_out = after.number - before.number - 1
    if 0 <= left_out <= between:  # nothing can be lost, which is so for nearly every pair
        return ODD if between - left_out > after.uncounted - before.uncounted else 0
    if missing := lost(before, after):
        return ONE_LOST if missing == 1 and before != START and after.number > before.number else LOST
    if follows(before, after):  # there is a repeated page between them
        return 0
    # An extra booklet is one odd thing too, or it would excuse any low number that was misread.
    return ODD if after.number <= before.number else ODD * _graphs(before, after).sheets


def _between(before: Numbered, after: Numbered) -> int:
    """How many different pages there are between two numbers."""
    return after.place - before.place - 1 - (after.copies - before.copies)


def lost(before: Numbered, after: Numbered) -> int:
    """How many pages at least are lost between two numbers, when a whole book cannot explain them."""
    between = _between(before, after)
    if before == START:
        return max(0, after.number - 1 - COVER_PAGES - between)
    if after.number <= before.number:
        own = after.number - 1  # An extra booklet starts again at 1, after the last page of the one before.
        return own - between if own > between else -(before.number + between - own) % SHEET_PAGES
    return _graphs(before, after).lost


class _Graphs(NamedTuple):
    lost: int
    sheets: int


def _graphs(before: Numbered, after: Numbered) -> _Graphs:
    """How few pages are lost between two numbers, and how many graph sheets that takes.

    Every page that is no graph sheet takes one number, or none if it is a map or was scanned twice.
    """
    too_many = max(0, after.number - before.number - 1 - _between(before, after))
    seen = after.graphs - before.graphs
    single = min(after.unread - before.unread, too_many // (GRAPH_PAGES - 1))
    ways = [_Graphs(too_many, 0)]
    if seen <= single:  # else some graph paper would count as a common page
        ways.append(_Graphs(too_many - single * (GRAPH_PAGES - 1), single))
    if too_many >= GRAPH_PAGES - 2 >= seen and after.graph_pairs > before.graph_pairs:
        ways.append(_Graphs(too_many - (GRAPH_PAGES - 2), 1))
    return min(ways)
