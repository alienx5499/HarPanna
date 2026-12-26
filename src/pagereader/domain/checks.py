"""The rules that turn what was read in a scan into the places a person should look at."""

from collections.abc import Sequence
from dataclasses import replace
from itertools import pairwise

from .books import NOT_READABLE, Fault, Finding, Reading
from .page_numbers import COVER, START, Numbered, follows, likeliest_line, lost, numbered, with_cover
from .page_order import put_in_order, wrong_order


def check_numbers(readings: Sequence[Reading]) -> tuple[Finding, ...]:
    """The baseline: what the printed page numbers alone can tell."""
    line = likeliest_line(numbered(readings))
    fitting = {each.place for each in line}
    first = {each.number: each.place for each in reversed(line)}
    repeated = [
        Finding(r.place, Fault.REPEATED, f"Page {first[r.number]} has the same printed number, {r.number}.")
        for r in readings
        if r.number in first and r.place not in fitting
    ]
    return _one_per_place([*repeated, *_missing_pages(line)])


def check(readings: Sequence[Reading]) -> tuple[Finding, ...]:
    """Weighs the numbers, the handwriting and the look of the pages against each other.

    If the reader could not tell, that counts neither for nor against a page.
    """
    counted = with_cover(readings)
    mixed, line = wrong_order(counted)
    repeated = _repeated(readings)
    if repeated:
        copies = {copy.place for copy in repeated}
        line = likeliest_line(numbered(put_in_order(counted, mixed), copies))
    findings = _one_per_place(
        [
            *_turned(readings),
            *_unreadable(counted),
            *repeated,
            *mixed,
            *_missing_pages(line, _often_too_low(counted, line)),
            *_another_hand(counted, line),
        ]
    )
    return _joined(findings)


def _unreadable(readings: Sequence[Reading]) -> list[Finding]:
    """A sharp page passes all the same: with next to nothing or no answer on it, or its number on top."""
    reason = f"This page is {NOT_READABLE}."
    numbers = numbered(readings) if any(r.readable is False for r in readings) else []

    def upright(place: int) -> bool:
        return any(page.place == place and _continues(page, numbers) for page in numbers)

    return [
        Finding(r.place, Fault.UNREADABLE, reason)
        for r in readings
        if r.readable is False and not (r.sharp and (r.unmarked or r.no_answer or upright(r.place)))
    ]


def _turned(readings: Sequence[Reading]) -> list[Finding]:
    """The number counts only if it belongs at its place: a map has numbers of its own."""
    from_below = [
        Numbered(r.place, r.number_from_below)
        for r in readings
        if r.number_from_below is not None and not (r.empty and r.sharp)
    ]
    upright = numbered(readings) if from_below else []
    return [
        Finding(
            page.place,
            Fault.UNREADABLE,
            f"This page is not the right way up. The number printed on it is {page.number}.",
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
    before = max((each for each in others if each.place < page.place), default=None)
    after = min((each for each in others if each.place > page.place), default=None)
    return [each for each in (before, after) if each]


def _repeated(readings: Sequence[Reading]) -> list[Finding]:
    """Pages that look the same, unless their numbers show that they are different pages."""
    number = {r.place: r.number for r in readings}
    return [
        Finding(r.place, Fault.REPEATED, f"This page looks the same as page {r.repeats}.")
        for r in readings
        if r.repeats is not None and len({r.number, number[r.repeats]} - {None}) < 2
    ]


def _missing_pages(line: Sequence[Numbered], often_too_low: bool = False) -> list[Finding]:
    """The gap is somewhere between the two numbers, so every page after the first of them is named.

    That one is named as well if it can be too low by one, because then the gap is right before it.
    """
    return [
        Finding(
            after.place,
            Fault.MISSING,
            _jump(before, after),
            _stretch(before.place + (not doubted), after.place),
        )
        for before, after in pairwise(line)
        if lost(before, after)
        for doubted in [often_too_low and _closed_by_one(before, after)]
    ]


TOO_LOW_AGAIN = 2
"""From this many such pages on, the scan makes numbers look one too low, and it is not a single misread."""


def _often_too_low(readings: Sequence[Reading], line: Sequence[Numbered]) -> bool:
    fitting = {each.place for each in line}
    ahead = {each.number - each.place for each in line}
    low = [r for r in readings if r.number and r.place not in fitting and r.number + 1 - r.place in ahead]
    return len(low) >= TOO_LOW_AGAIN


def _closed_by_one(before: Numbered, after: Numbered) -> bool:
    """Whether nothing is lost between the two if the first is really one higher."""
    higher = before._replace(number=before.number + 1)
    return before != START and higher.number < after.number and not lost(higher, after)


def _stretch(first: int, last: int) -> int | None:
    return first if first < last else None


def _another_hand(readings: Sequence[Reading], line: Sequence[Numbered]) -> list[Finding]:
    """A map, a graph sheet and a cover have little handwriting and no page number, so they are left out."""
    reason = "The handwriting is not like the rest of the book."
    unread = f"{reason} It may also lie the wrong way up, because no page number was seen."
    counted = {place for before, after in pairwise(line) for place in _counted(before, after)}
    return [
        Finding(r.place, Fault.FOREIGN, reason if r.number is not None else unread)
        for r in readings
        if r.in_another_hand
        and not (r.no_answer or r.may_be_empty)
        and (r.place, r.number) != COVER[:2]
        and (r.number is not None or r.place in counted)
    ]


def _counted(before: Numbered, after: Numbered) -> range:
    """The places between two numbers, if each of them takes a number, so that no map or cover is there."""
    all_count = after.number - before.number == after.place - before.place
    return range(before.place + 1, after.place if all_count else 0)


def _jump(before: Numbered, after: Numbered) -> str:
    gone = lost(before, after)
    if before == START:
        seen = f"The first printed number is {after.number}"
    elif after.number <= before.number:
        seen = f"The printed numbers start again at {after.number}"
    else:
        seen = f"The printed numbers jump from {before.number} to {after.number}"
    return f"{seen}, so at least {gone} {'page is' if gone == 1 else 'pages are'} missing."


def _joined(findings: Sequence[Finding]) -> tuple[Finding, ...]:
    """Pages beside each other with the same fault for the same reason are one finding."""
    joined: list[Finding] = []
    for one in findings:
        last = joined[-1] if joined else None
        same = last and (last.fault, last.reason, last.place + 1) == (one.fault, one.reason, one.places[0])
        if last and same:
            joined[-1] = replace(one, since=last.places[0])
        else:
            joined.append(one)
    return tuple(joined)


def _one_per_place(findings: Sequence[Finding]) -> tuple[Finding, ...]:
    """In the order of the book. The first finding at a place wins."""
    first = {finding.place: finding for finding in reversed(findings)}
    return tuple(first[place] for place in sorted(first))
