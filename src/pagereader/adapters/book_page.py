"""The screen for one checked book: can it go to a marker, and if not, which page to look at and why."""

from base64 import b64encode
from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image

from ..domain.books import CheckedScan, Fault, Finding, Reading, Sheet
from ..domain.checks import odd_steps
from ..domain.errors import CannotContinue
from .masking import Masks, masked_page
from .templates import template

WIDEST_VIEW = 3
"""More pages than this side by side are too small to read."""


@dataclass(frozen=True)
class Spread:
    """Pages to show side by side. The readings of `place` are shown with them."""

    place: int
    shows: tuple[int, ...]
    title: str
    reason: str
    same: bool = False
    """The pages are two copies, so there is no join between them to look at."""


def book_page(
    title: str, checked: CheckedScan, documents: Path, masks: Masks | None, notes: Sequence[str] = ()
) -> str:
    """One HTML file with everything inside. It holds page pictures, so it stays on this machine.

    Without masks it is a new book. The screen then says that names are not covered.
    """
    sheets, readings = checked.scan.sheets, checked.readings
    if not sheets or [r.place for r in readings] != list(range(1, len(sheets) + 1)):
        raise CannotContinue(
            f"{checked.scan.id} needs one reading for each of its {len(sheets)} pages, in order."
        )
    return template("book_page.html").render(
        title=title,
        findings=[_spread(finding, readings) for finding in checked.findings],
        published=masks is not None and checked.scan.as_published,
        covered=masks is not None,
        notes=notes,
        jumps=[] if checked.findings else _jumps(readings),
        pages=[
            {
                "reading": reading,
                "shows": _beside(reading.place, len(sheets)),
                "answers": _answers(reading),
                "picture": _picture(sheet, documents, masks),
            }
            for reading, sheet in zip(readings, sheets, strict=True)
        ],
        flagged={finding.place for finding in checked.findings},
    )


def _spread(finding: Finding, readings: Sequence[Reading]) -> Spread:
    place, twin = finding.place, None
    shows = _beside(place, len(readings))
    if finding.fault is Fault.REPEATED:
        twin = readings[place - 1].repeats
        shows = (twin, place) if twin else shows
    elif finding.fault is Fault.MISSING:
        shows = _across(place, readings) or shows
    return Spread(
        place=place,
        shows=shows,
        title=f"Place {place}: {finding.fault.shown}",
        reason=finding.reason,
        same=twin is not None,
    )


def _jumps(readings: Sequence[Reading]) -> list[Spread]:
    """The odd steps in the printed numbers that the check let pass, so that a person knows it saw them."""
    return [
        Spread(
            place=after.place,
            shows=tuple(range(before.place, after.place + 1))[-WIDEST_VIEW:],
            title=f"Printed {before.number} to {after.number}",
            reason=f"The printed numbers go from {before.number} to {after.number}"
            + (
                f", but the writing carries on into place {after.place}."
                if readings[after.place - 1].carries_on
                else ". No other reading shows a fault here."
            ),
        )
        for before, after in odd_steps(readings)
    ]


def _across(place: int, readings: Sequence[Reading]) -> tuple[int, ...]:
    """From the last printed number to the place, because maps and graph sheets can lie between the two."""
    numbered = [r.place for r in readings[: place - 1] if r.number is not None]
    return (numbered[-1], *range(numbered[-1] + 1, place)[-2:], place) if numbered else ()


def _beside(place: int, count: int) -> tuple[int, ...]:
    """The page with the one before it. The first page is shown with the one after it."""
    return (place - 1, place) if place > 1 else (1, 2)[:count]


def _answers(reading: Reading) -> list[tuple[str, str]]:
    def said(answer: bool | None, unsaid: str = "Could not tell") -> str:
        return unsaid if answer is None else "Yes" if answer else "No"

    not_known = "Not known"  # not asked where it could not hold the book, or the reader could not tell
    answers = [
        ("Printed number", "None seen" if reading.number is None else str(reading.number)),
        ("Starts a new answer", said(reading.starts_answer, not_known)),
        (
            "Carries on from the page before",
            "First page" if reading.place == 1 else said(reading.carries_on, not_known),
        ),
        ("Sharp and the right way up", said(reading.readable)),
    ]
    if reading.strangeness is not None:
        answers.append(("Handwriting", f"{reading.strangeness:.1f} times as far from the rest as usual"))
    return [*answers, ("Looks the same as", f"Place {reading.repeats}")] if reading.repeats else answers


def _picture(sheet: Sheet, documents: Path, masks: Masks | None) -> dict[str, str | int]:
    page: Image.Image = masked_page(sheet, documents, masks)
    file = BytesIO()
    page.save(file, "WEBP", quality=72)
    return {"data": b64encode(file.getvalue()).decode(), "width": page.width, "height": page.height}
