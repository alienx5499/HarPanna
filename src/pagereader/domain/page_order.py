"""Finds pages that are all there, but not in the right order."""

from collections.abc import Sequence
from dataclasses import replace
from itertools import pairwise

from .books import Fault, Finding, Reading
from .page_numbers import Numbered, explained, follows, lost, numbered


def wrong_order(readings: Sequence[Reading]) -> list[Finding]:
    """Neighbours that have all the numbers which belong at their places, but not in this order."""
    numbers = numbered(readings)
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
    return [*findings, *_changed_places(put_in_order(readings, findings))]


def _changed_places(readings: Sequence[Reading]) -> list[Finding]:
    """Two neighbours, where the numbers of the whole book are easier to explain once they change places."""
    findings: list[Finding] = []
    cost = explained(numbered(readings))[0]
    while cost:
        ways = []
        for one, other in pairwise(readings):
            if _in_step_at(other.place, one, readings) or _in_step_at(one.place, other, readings):
                changed = put_in_order(readings, [_change(one, other)])
                less, line = explained(numbered(changed))
                if less < cost and _shown_by(line, one, other):
                    ways.append((less, one.place, changed, _change(one, other)))
        if not ways:
            break
        cost, _, readings, found = min(ways, key=lambda way: way[:2])
        findings.append(found)
    return findings


NEAR = 4
"""So many pages on, a number still tells which one to expect. A map or a cover in between changes that."""


def _in_step_at(place: int, page: Reading, readings: Sequence[Reading]) -> bool:
    """Whether its number is the one to expect at that place, going by some other page nearby."""
    return page.number is not None and any(
        each.number is not None and each.number - each.place == page.number - place
        for each in readings[max(0, page.place - 1 - NEAR) : page.place + NEAR]
        if each.place != page.place
    )


def _shown_by(line: Sequence[Numbered], one: Reading, other: Reading) -> bool:
    """Whether the numbers that are believed after the change leave no gap around the two.

    One number alone can be misread, so it must be in step with the numbers before and after it. If it is
    too low by one, which is the usual misread, the other page must have none.
    """
    moved = [index for index, each in enumerate(line) if each.place in (one.place, other.place)]
    if not moved:
        return False
    around = line[max(0, moved[0] - 1) : moved[-1] + 2]
    if len(moved) == 2:
        return not any(lost(before, after) for before, after in pairwise(around))
    in_step = (
        len(around) == 3 and around[0].place > 1 and all(_next_in_line(*two) for two in pairwise(around))
    )
    return in_step and (line[moved[0]].place == other.place or one.number is None)


def _next_in_line(before: Numbered, after: Numbered) -> bool:
    """Whether every page between them counts, also across the start of an extra booklet."""
    if after.number <= before.number:
        return not lost(before, after)
    return after.number - before.number == after.place - before.place


def _change(one: Reading, other: Reading) -> Finding:
    if one.number is not None and other.number == one.number - 1:
        reason = f"The printed page numbers follow each other as {one.number}, {other.number}."
    elif one.number is None:
        reason = f"Page number {other.number} belongs at place {one.place}."
    else:
        reason = f"Page number {one.number} belongs at place {other.place}."
    return Finding(other.place, Fault.SWAPPED, reason, one.place)


def _end_of_mix(numbers: Sequence[Numbered], start: int) -> int | None:
    """Where the shortest mixed-up run ends that begins here and fits between the numbers around it."""
    for end in range(start + 2, len(numbers) + 1):
        run = numbers[start:end]
        if run[-1].place - run[0].place != len(run) - 1:
            return None  # a page without a number is among them
        least, most = min(each.number for each in run), max(each.number for each in run)
        if run[0].number == least:
            if not start or follows(numbers[start - 1], run[0]):
                return None  # it is where it belongs
            continue
        whole = most - least == len(run) - 1 == len({each.number for each in run}) - 1
        fits_before = not start or follows(numbers[start - 1], run[0]._replace(number=least))
        fits_after = end == len(numbers) or follows(run[-1]._replace(number=most), numbers[end])
        if whole and fits_before and fits_after:
            return end
    return None


def put_in_order(readings: Sequence[Reading], mixed: Sequence[Finding]) -> list[Reading]:
    """With the numbers moved to where they belong, so that they do not look like a gap as well."""
    number = {r.place: r.number for r in readings}
    for finding in mixed:
        seen = [number[place] for place in finding.places]
        # Two change places, also where one is not known. Of more than two every number was read.
        number.update(
            zip(finding.places, seen[::-1] if len(seen) == 2 else sorted(filter(None, seen)), strict=True)
        )
    return [r if r.number == number[r.place] else replace(r, number=number[r.place]) for r in readings]
