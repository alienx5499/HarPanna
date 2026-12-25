"""The rules that turn what was read in a scan into the places a person should look at."""

from collections.abc import Sequence
from itertools import pairwise

from .books import NOT_READABLE, Fault, Finding, Reading
from .page_numbers import START, Numbered, follows, likeliest_line, lost, numbered
from .page_order import put_in_order, wrong_order

ANOTHER_HAND = 2.0
"""A page this many times as far from the rest of the book as is usual was written by someone else."""


def check_numbers(readings: Sequence[Reading]) -> tuple[Finding, ...]:
    """The baseline: what the printed page numbers alone can tell."""
    line = likeliest_line(numbered(readings))
    fitting = {each.place for each in line}
    first = {each.number: each.place for each in reversed(line)}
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
    mixed = wrong_order(readings)
    repeated = _repeated(readings)
    line = likeliest_line(numbered(put_in_order(readings, mixed), copies={copy.place for copy in repeated}))
    return _one_per_place(
        [
            *_upside_down(readings),
            *_unreadable(readings),
            *repeated,
            *mixed,
            *_missing_pages(line),
            *_another_hand(readings),
        ]
    )


def _unreadable(readings: Sequence[Reading]) -> list[Finding]:
    """A sharp page passes all the same, if no answer is on it or its own number was read at the top."""
    reason = f"This page is {NOT_READABLE}."
    numbers = numbered(readings)
    upright = {page.place for page in numbers if _continues(page, numbers)}
    return [
        Finding(r.place, Fault.UNREADABLE, reason)
        for r in readings
        if r.readable is False and not (r.sharp and (r.no_answer or r.place in upright))
    ]


def _upside_down(readings: Sequence[Reading]) -> list[Finding]:
    """The number counts only if it belongs at its place: a map has numbers of its own."""
    from_below = [Numbered(r.place, r.number_from_below) for r in readings if r.number_from_below is not None]
    upright = numbered(readings)
    return [
        Finding(
            page.place,
            Fault.UNREADABLE,
            f"This page is upside down. After a half turn its page number is {page.number}.",
        )
        for page in from_below
        if _belongs(page, upright) or _continues(page, [*upright, *from_below])
    ]


def _belongs(page: Numbered, others: Sequence[Numbered]) -> bool:
    """Whether the number fits between those before and after it."""
    line = sorted([page, *_beside(page, others)])
    return len(line) > 1 and all(follows(one, other) for one, other in pairwise(line))


def _continues(page: Numbered, others: Sequence[Numbered]) -> bool:
    """Whether it is exactly the number to expect from one neighbour. The other one may be misread."""
    return any(page.number - other.number == page.place - other.place for other in _beside(page, others))


def _beside(page: Numbered, others: Sequence[Numbered]) -> list[Numbered]:
    before = [each for each in others if each.place < page.place]
    after = [each for each in others if each.place > page.place]
    return [*sorted(before)[-1:], *sorted(after)[:1]]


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
        for before, after in pairwise(line)
        if lost(before, after)
    ]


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


def _jump(before: Numbered, after: Numbered) -> str:
    gone = lost(before, after)
    if before == START:
        seen = f"The first page number is {after.number}"
    elif after.number <= before.number:
        seen = f"The page numbers start again at {after.number}"
    else:
        seen = f"The page number jumps from {before.number} to {after.number}"
    return f"{seen}, so at least {gone} {'page is' if gone == 1 else 'pages are'} missing."


def _one_per_place(findings: Sequence[Finding]) -> tuple[Finding, ...]:
    """In the order of the book. The first finding at a place wins."""
    first = {finding.place: finding for finding in reversed(findings)}
    return tuple(first[place] for place in sorted(first))
