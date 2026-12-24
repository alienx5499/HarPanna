"""The rules that turn what was read in a scan into the places a person should look at."""

from collections.abc import Iterator, Sequence
from itertools import pairwise
from typing import NamedTuple

from .books import NOT_READABLE, Fault, Finding, Reading

COVER_PAGES = 2
"""The cover pages are numbered but not scanned, so a whole book starts at page 3 or before."""
GRAPH_PAGES = 4
"""A graph sheet is one picture in the scan, but the printed numbers count it as four pages."""
ODD, LOST = 2, 3
"""What an explanation costs. One odd thing, a misread or a graph sheet, is likelier than a lost page.
Two odd things are not."""

ANOTHER_HAND = 2.0
"""A page this many times as far from the rest of the book as is usual was written by someone else."""


class Numbered(NamedTuple):
    """A place where a page number was read."""

    place: int
    number: int
    unread: int
    """How many places before it have no number."""


START = Numbered(place=0, number=0, unread=0)


def check_numbers(readings: Sequence[Reading]) -> tuple[Finding, ...]:
    """The baseline: what the printed page numbers alone can tell."""
    line = _line(readings)
    fitting = {numbered.place for numbered in line}
    first = {numbered.number: numbered.place for numbered in reversed(line)}
    repeated = [
        Finding(r.place, Fault.REPEATED, f"Page number {r.number} is also at place {first[r.number]}.")
        for r in readings
        if r.number in first and r.place not in fitting
    ]
    missing = [Finding(after.place, Fault.MISSING, _jump(before, after)) for before, after in _jumps(line)]
    return _one_per_place(repeated + missing)


def check(readings: Sequence[Reading]) -> tuple[Finding, ...]:
    """Weighs the numbers, the writing, the hand and the look of the pages against each other.

    What the reader could not tell is no proof for or against a page.
    """
    findings = _explained(readings)
    return _one_per_place([*findings, *_foreign(readings, {finding.place for finding in findings})])


def _explained(readings: Sequence[Reading]) -> tuple[Finding, ...]:
    """What is found without asking how the pages join. A break beside one of these is explained by it."""
    return _one_per_place(
        [*_unreadable(readings), *_repeated(readings), *_missing_pages(readings), *_another_hand(readings)]
    )


def joins_to_ask(readings: Sequence[Reading]) -> set[int]:
    """The places where `check` can still use whether the writing carries on, with what is known so far.

    Ask, fill in the answers and call it again until nothing new comes. A break away from a jump counts only
    beside another one, so every second join is asked first, and the others only beside a break.
    """
    asked = {
        r.place
        for before, after in _jumps(_line(readings))
        for r in readings
        if before.place < r.place <= after.place
    }
    broken = {r.place for r in readings if r.carries_on is False}
    explained = {finding.place for finding in _explained(readings)}
    for three in _threes(readings):
        if _may_be_foreign(three, explained):
            first, second = sorted((three[1].place, three[2].place), key=lambda place: place % 2)
            asked |= {first, second} if first in broken else {first}
    return asked


def odd_steps(readings: Sequence[Reading]) -> list[tuple[Numbered, Numbered]]:
    """Where the numbers go back, or go ahead of the pages, whether or not `check` explains it.

    Near the first and the last page a lost page looks like a misread number, so `check` lets it pass.
    """
    numbers = _numbers(readings)
    # A number between two that follow each other is in line with them, or was misread. Neither is odd.
    kept = [
        each
        for i, each in enumerate(numbers)
        if not 0 < i < len(numbers) - 1 or not _follows(numbers[i - 1], numbers[i + 1])
    ]
    return [(before, after) for before, after in pairwise(kept) if not _follows(before, after)]


def _follows(before: Numbered, after: Numbered) -> bool:
    """Whether the number goes up by no more than the places between. A page may have none."""
    return 0 < after.number - before.number <= after.place - before.place


def _unreadable(readings: Sequence[Reading]) -> list[Finding]:
    reason = f"This page is {NOT_READABLE}."
    return [Finding(r.place, Fault.UNREADABLE, reason) for r in readings if r.readable is False]


def _repeated(readings: Sequence[Reading]) -> list[Finding]:
    """Pages that look the same, unless their numbers show that they are different pages."""
    number = {r.place: r.number for r in readings}
    return [
        Finding(r.place, Fault.REPEATED, f"This page looks the same as the one at place {r.repeats}.")
        for r in readings
        if r.repeats is not None and len({r.number, number[r.repeats]} - {None}) < 2
    ]


def _missing_pages(readings: Sequence[Reading]) -> list[Finding]:
    """Jumps in the numbers, each at the join where the writing breaks off, if one does."""
    findings = []
    for before, after in _jumps(_line(readings)):
        across = [r for r in readings if before.place < r.place <= after.place]
        if _lost(before, after) >= GRAPH_PAGES and all(r.carries_on for r in across):
            continue  # Only a graph sheet was left out: no writing is lost.
        broken = [r.place for r in across if r.carries_on is False and r.starts_answer is False]
        findings.append(Finding((broken or [after.place])[0], Fault.MISSING, _jump(before, after)))
    return findings


def _another_hand(readings: Sequence[Reading]) -> list[Finding]:
    """A map, a graph sheet and a cover have little handwriting and no page number, so they are left out."""
    reason = "The handwriting is not like the rest of the book."
    return [
        Finding(r.place, Fault.FOREIGN, reason)
        for r in readings
        if r.number is not None and r.strangeness is not None and r.strangeness > ANOTHER_HAND
    ]


def _foreign(readings: Sequence[Reading], explained: set[int]) -> list[Finding]:
    """Pages whose writing fits neither neighbour, when a new answer does not explain both breaks."""
    reason = "The writing does not carry on from the page before, nor into the next page."
    findings: list[Finding] = []
    for three in _threes(readings):
        _, page, following = three
        if (
            _may_be_foreign(three, explained)
            and page.carries_on is following.carries_on is False
            and False in (page.starts_answer, following.starts_answer)
        ):
            explained = explained | {page.place}
            findings.append(Finding(page.place, Fault.FOREIGN, reason))
    return findings


def _threes(readings: Sequence[Reading]) -> Iterator[tuple[Reading, Reading, Reading]]:
    """Each page with the one before it and the one after it."""
    return zip(readings, readings[1:], readings[2:], strict=False)


def _may_be_foreign(three: tuple[Reading, Reading, Reading], explained: set[int]) -> bool:
    """A graph sheet, a map and a cover have no number, and no writing runs through them, so all three pages
    need one. A break beside a page that already has a finding is explained by that finding.
    """
    return not explained & {r.place for r in three} and all(r.number is not None for r in three)


def _numbers(readings: Sequence[Reading]) -> list[Numbered]:
    numbers: list[Numbered] = []
    for index, reading in enumerate(readings):
        if reading.number is not None:
            numbers.append(Numbered(reading.place, reading.number, unread=index - len(numbers)))
    return numbers


def _line(readings: Sequence[Reading]) -> tuple[Numbered, ...]:
    """The numbers left when the whole book is explained at the lowest cost. The others are out of place."""
    numbers = _numbers(readings)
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
    return LOST if _lost(before, after) else ODD * _graphs(before, after)


def _jumps(line: Sequence[Numbered]) -> list[tuple[Numbered, Numbered]]:
    return [(before, after) for before, after in pairwise(line) if _lost(before, after)]


def _lost(before: Numbered, after: Numbered) -> int:
    """How many pages at least are lost between two numbers, when a whole book cannot explain them."""
    between = after.place - before.place - 1
    if before == START:
        return max(0, after.number - after.place - COVER_PAGES)
    if after.number <= before.number:
        return max(0, after.number - 1 - between)  # An extra booklet starts again at 1.
    graphs = _graphs(before, after)
    # Every other page between them takes one number, or none if it is a map or was scanned twice.
    return max(0, after.number - before.number - 1 - GRAPH_PAGES * graphs - (between - graphs))


def _graphs(before: Numbered, after: Numbered) -> int:
    """How many of the unread places between two numbers can be graph sheets."""
    return min(after.unread - before.unread, max(0, after.number - before.number - 1) // GRAPH_PAGES)


def _jump(before: Numbered, after: Numbered) -> str:
    lost = _lost(before, after)
    if before == START:
        seen = f"The first page number is {after.number}"
    elif after.number <= before.number:
        seen = f"The page numbers start again at {after.number}"
    else:
        seen = f"The page number jumps from {before.number} to {after.number}"
    return f"{seen}, so at least {lost} {'page is' if lost == 1 else 'pages are'} missing."


def _one_per_place(findings: Sequence[Finding]) -> tuple[Finding, ...]:
    """In the order of the book. The first finding at a place wins."""
    first = {finding.place: finding for finding in reversed(findings)}
    return tuple(first[place] for place in sorted(first))
