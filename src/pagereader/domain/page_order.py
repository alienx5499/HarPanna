"""Finds pages that are in the wrong order although none is missing."""

from collections.abc import Sequence
from dataclasses import replace
from itertools import pairwise

from .books import Fault, Finding, Reading
from .page_numbers import Explained, Numbered, explained, follows, lost, numbered


def wrong_order(readings: Sequence[Reading]) -> tuple[list[Finding], Sequence[Numbered]]:
    """Neighbours that have all the numbers which belong at their places, but not in this order.

    With them come the numbers that are believed once those pages are put in order.
    """
    numbers = numbered(readings)
    findings = []
    start = 0
    while start < len(numbers):
        end = _end_of_mix(numbers, start)
        if end:
            mix = numbers[start:end]
            seen = ", ".join(str(each.number) for each in mix)
            reason = f"The printed numbers follow each other as {seen}."
            findings.append(Finding(mix[-1].place, Fault.SWAPPED, reason, mix[0].place))
        start = end or start + 1
    if findings:
        readings = put_in_order(readings, findings)
        numbers = numbered(readings)
    changes, line = _changed_places(readings, explained(numbers))
    return [*findings, *changes], line


def _changed_places(
    readings: Sequence[Reading], known: Explained
) -> tuple[list[Finding], Sequence[Numbered]]:
    """Two neighbours, where the numbers of the whole book are easier to explain once they change places."""
    findings: list[Finding] = []
    while known.cost:
        ways = []
        for one, other in pairwise(readings):
            in_step = _in_step_at(other.place, one, readings) or _in_step_at(one.place, other, readings)
            if in_step and _can_be_shown(one, other, readings):
                changed = put_in_order(readings, [_change(one, other)])
                now = explained(numbered(changed), known)
                if now.cost < known.cost and _shown_by(now.believed, one, other, readings):
                    ways.append((now.cost, one.place, changed, now, _change(one, other)))
        if not ways:
            break
        _, _, readings, known, found = min(ways, key=lambda way: way[:2])
        findings.append(found)
    return findings, known.believed


NEAR = 4
"""A number says what to expect for this many pages. Further away, a map or cover may lie in between."""


def _in_step_at(place: int, page: Reading, readings: Sequence[Reading]) -> bool:
    """Whether its number is the one to expect at that place, going by some other page nearby."""
    return page.number is not None and any(
        each.number is not None and each.number - each.place == page.number - place
        for each in readings[max(0, page.place - 1 - NEAR) : page.place + NEAR]
        if each.place != page.place
    )


def _can_be_shown(one: Reading, other: Reading, readings: Sequence[Reading]) -> bool:
    """Whether `_shown_by` can hold after the change. It spares explaining the whole book when it cannot."""
    moved = [
        Numbered(place, page.number)
        for place, page in ((one.place, other), (other.place, one))
        if page.number is not None
    ]
    if len(moved) == 2 and not lost(*moved):
        return True  # both can be believed
    # Else only one is believed, in step with a number on each side or where a booklet starts again.
    return any(
        any(
            each.number is not None and (each.number >= number or number - each.number == place - each.place)
            for each in readings[: one.place - 1]
        )
        and any(
            each.number is not None and (each.number <= number or each.number - number == each.place - place)
            for each in readings[other.place :]
        )
        for place, number, *_ in moved
    )


def _shown_by(line: Sequence[Numbered], one: Reading, other: Reading, readings: Sequence[Reading]) -> bool:
    """Whether the numbers that are believed after the change leave no gap around the two.

    One number alone can be misread, so it must be in step with the numbers before and after it. If it is
    too low by one, which is the usual misread, the other page must have none, or one that says nothing.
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
    if not in_step or line[moved[0]].place == other.place:
        return in_step
    return _says_nothing(one.number, line, readings) and _is_often_read(line[moved[0]].number, line)


MISREAD_AGAIN = 2
"""From this many pages on, a number that does not belong there comes from the scan and not from the page."""


def _says_nothing(number: int | None, line: Sequence[Numbered], readings: Sequence[Reading]) -> bool:
    """None was seen, or the same wrong one again and again: cut off, or of another page that shows."""
    seen = sum(each.number == number for each in readings)
    return number is None or seen - sum(each.number == number for each in line) >= MISREAD_AGAIN


RARE_SIDE = 0.5
"""Numbers on one side of the sheets are cut off, if so few of them are read for each one on the other."""


def _is_often_read(number: int, line: Sequence[Numbered]) -> bool:
    """Whether the scan shows the numbers on this side of a sheet. Even numbers are all on one side."""
    same = sum((each.number - number) % 2 == 0 for each in line)
    return same >= RARE_SIDE * (len(line) - same)


def _next_in_line(before: Numbered, after: Numbered) -> bool:
    """Whether every page between them counts, also across the start of an extra booklet."""
    if after.number <= before.number:
        return not lost(before, after)
    return after.number - before.number == after.place - before.place


def _change(one: Reading, other: Reading) -> Finding:
    if one.number is not None and other.number == one.number - 1:
        reason = f"The printed numbers follow each other as {one.number}, {other.number}."
    elif one.number is None:
        reason = f"The page with the printed number {other.number} should come as page {one.place}."
    else:
        reason = f"The page with the printed number {one.number} should come as page {other.place}."
    return Finding(other.place, Fault.SWAPPED, reason, one.place)


def _end_of_mix(numbers: Sequence[Numbered], start: int) -> int | None:
    """Where the shortest mixed-up run ends that begins here and fits between the numbers around it."""
    first = numbers[start]
    least = most = first.number
    seen = {first.number}
    for end in range(start + 2, len(numbers) + 1):
        last = numbers[end - 1]
        if last.place - first.place != end - start - 1:
            return None  # a page without a number is among them
        if last.number in seen:
            return None  # with a number twice, one that belongs here is not there
        least, most = min(least, last.number), max(most, last.number)
        seen.add(last.number)
        if first.number == least:
            if not start or follows(numbers[start - 1], first):
                return None  # it is where it belongs
            continue
        whole = most - least == end - start - 1
        fits_before = not start or follows(numbers[start - 1], first._replace(number=least))
        fits_after = end == len(numbers) or follows(last._replace(number=most), numbers[end])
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
