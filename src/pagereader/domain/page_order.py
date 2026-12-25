"""Finds pages that are all there, but not in the right order."""

from collections.abc import Sequence
from dataclasses import replace

from .books import Fault, Finding, Reading
from .page_numbers import Numbered, follows, numbered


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
    known = {place for finding in findings for place in finding.places}
    return [*findings, *(one for one in _beside_an_unread_page(numbers) if known.isdisjoint(one.places))]


def _beside_an_unread_page(numbers: Sequence[Numbered]) -> list[Finding]:
    """Two neighbours that changed places, where only one of them has a number that was read."""
    findings = []
    for before, one, after in zip(numbers, numbers[1:], numbers[2:], strict=False):
        step = before.number - before.place
        if after.number - after.place != step:
            continue
        belongs_at = one.number - step
        if abs(belongs_at - one.place) == 1 and before.place < belongs_at < after.place:
            first, last = sorted((one.place, belongs_at))
            reason = f"Page number {one.number} belongs at place {belongs_at}."
            findings.append(Finding(last, Fault.SWAPPED, reason, first))
    return findings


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
        read = sorted(n for n in seen if n is not None)
        # Where one is not known there are only two, and they change places.
        number.update(zip(finding.places, read if len(read) == len(seen) else reversed(seen), strict=True))
    return [replace(r, number=number[r.place]) for r in readings]
