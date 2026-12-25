"""The rules that turn what was read in a scan into the places a person should look at."""

from collections.abc import Sequence
from dataclasses import replace
from itertools import pairwise
from typing import NamedTuple

from .books import NOT_READABLE, Fault, Finding, Reading

COVER_PAGES = 2
"""The cover pages are numbered but not scanned, so a whole book starts at page 3 or before."""
GRAPH_PAGES = 4
"""A graph sheet is one picture in the scan, but the printed numbers count it as four pages."""
ODD, LOST, ONE_LOST = 2, 3, 1
"""What an explanation costs. One odd thing, a misread or a graph sheet, is likelier than lost pages.
Two odd things are not. A number that is just one too high for the page beside it is rarely a misread."""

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
    return _one_per_place([*repeated, *_missing_pages(line)])


def check(readings: Sequence[Reading]) -> tuple[Finding, ...]:
    """Weighs the numbers, the handwriting and the look of the pages against each other.

    What the reader could not tell is no proof for or against a page.
    """
    mixed = _wrong_order(readings)
    return _one_per_place(
        [
            *_upside_down(readings),
            *_unreadable(readings),
            *_repeated(readings),
            *mixed,
            *_missing_pages(_line(_put_in_order(readings, mixed))),
            *_another_hand(readings),
        ]
    )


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
    return [
        Finding(r.place, Fault.UNREADABLE, reason)
        for r in readings
        if r.readable is False and not r.no_answer
    ]


def _upside_down(readings: Sequence[Reading]) -> list[Finding]:
    """The number counts only between the numbers of the pages around it: a map has numbers of its own."""
    numbers = _numbers(readings)
    findings = []
    for r in readings:
        if r.number_from_below is None:
            continue
        before = [each for each in numbers if each.place < r.place][-1:]
        after = [each for each in numbers if each.place > r.place][:1]
        line = [*before, Numbered(r.place, r.number_from_below, unread=0), *after]
        same_step = any(e.number - r.number_from_below == e.place - r.place for e in (*before, *after))
        if same_step or (len(line) > 1 and all(_follows(one, other) for one, other in pairwise(line))):
            reason = f"This page is upside down. After a half turn its page number is {r.number_from_below}."
            findings.append(Finding(r.place, Fault.UNREADABLE, reason))
    return findings


def _repeated(readings: Sequence[Reading]) -> list[Finding]:
    """Pages that look the same, unless their numbers show that they are different pages."""
    number = {r.place: r.number for r in readings}
    return [
        Finding(r.place, Fault.REPEATED, f"This page looks the same as the one at place {r.repeats}.")
        for r in readings
        if r.repeats is not None and len({r.number, number[r.repeats]} - {None}) < 2
    ]


def _missing_pages(line: Sequence[Numbered]) -> list[Finding]:
    """The gap is somewhere between the two numbers, so every page after the first of them is named."""
    return [
        Finding(after.place, Fault.MISSING, _jump(before, after), _stretch(before.place + 1, after.place))
        for before, after in _jumps(line)
    ]


def _wrong_order(readings: Sequence[Reading]) -> list[Finding]:
    """Neighbours that have all the numbers which belong at their places, but not in this order."""
    numbers = _numbers(readings)
    findings = []
    start = 0
    while start < len(numbers):
        end = _end_of_mix(numbers, start)
        if end:
            mix = numbers[start:end]
            seen = ", ".join(str(each.number) for each in mix)
            reason = f"The printed page numbers follow each other as {seen}."
            findings.append(Finding(mix[-1].place, Fault.SWAPPED, reason, mix[0].place))
        start = end or start + 1
    return findings


def _end_of_mix(numbers: Sequence[Numbered], start: int) -> int | None:
    """Where the shortest mixed-up run ends that begins here and fits between the numbers around it."""
    for end in range(start + 2, len(numbers) + 1):
        run = numbers[start:end]
        if run[-1].place - run[0].place != len(run) - 1:
            return None  # a page without a number is among them
        least, most = min(each.number for each in run), max(each.number for each in run)
        if run[0].number == least:
            if not start or _follows(numbers[start - 1], run[0]):
                return None  # it is where it belongs
            continue
        whole = most - least == len(run) - 1 == len({each.number for each in run}) - 1
        fits_before = not start or _follows(numbers[start - 1], run[0]._replace(number=least))
        fits_after = end == len(numbers) or _follows(run[-1]._replace(number=most), numbers[end])
        if whole and fits_before and fits_after:
            return end
    return None


def _put_in_order(readings: Sequence[Reading], mixed: Sequence[Finding]) -> list[Reading]:
    """With the numbers sorted where they are mixed up, so that they do not look like a gap as well."""
    number = {r.place: r.number for r in readings}
    for finding in mixed:
        found = sorted(n for place in finding.places if (n := number[place]) is not None)
        number.update(zip(finding.places, found, strict=True))
    return [replace(r, number=number[r.place]) for r in readings]


def _stretch(first: int, last: int) -> int | None:
    return first if first < last else None


def _another_hand(readings: Sequence[Reading]) -> list[Finding]:
    """A map, a graph sheet and a cover have little handwriting and no page number, so they are left out."""
    reason = "The handwriting is not like the rest of the book."
    return [
        Finding(r.place, Fault.FOREIGN, reason)
        for r in readings
        if r.number is not None and not r.no_answer and (r.strangeness or 0) > ANOTHER_HAND
    ]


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
    if before != START and (after.place - before.place, after.number - before.number) == (1, 2):
        return ONE_LOST
    if _lost(before, after):
        return LOST
    # An extra booklet is one odd thing too, or it would excuse any low number that was misread.
    return ODD if after.number <= before.number else ODD * _graphs(before, after)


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
