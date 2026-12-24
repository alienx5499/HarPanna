"""The screen for one checked book: can it go to a marker, and if not, which scan to look at and why."""

from base64 import b64encode
from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO
from itertools import pairwise
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from PIL import Image

from ..domain.books import CheckedScan, Fault, Finding, Reading, Sheet
from ..domain.errors import CannotContinue
from .masking import Masks, masked_page

WIDEST_VIEW = 3
"""More pages than this side by side are too small to read."""


@dataclass(frozen=True)
class View:
    """Pages to show side by side. The readings of `place` are shown with them."""

    place: int
    shows: tuple[int, ...]
    title: str
    reason: str
    same: bool = False
    """The pages are two copies, so there is no join between them to look at."""


def book_page(title: str, checked: CheckedScan, documents: Path, masks: Masks) -> str:
    """One HTML file with everything inside. It holds page pictures, so it stays on this machine."""
    sheets, readings = checked.scan.sheets, checked.readings
    if not sheets or [r.place for r in readings] != list(range(1, len(sheets) + 1)):
        raise CannotContinue(
            f"{checked.scan.id} needs one reading for each of its {len(sheets)} pages, in order."
        )
    templates = Environment(
        loader=FileSystemLoader(Path(__file__).parent),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
    )
    return templates.get_template("book_page.html").render(
        title=title,
        findings=[_finding_view(finding, readings) for finding in checked.findings],
        jumps=[] if checked.findings else _jump_views(readings),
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


def _finding_view(finding: Finding, readings: Sequence[Reading]) -> View:
    twin = readings[finding.place - 1].repeats if finding.fault is Fault.REPEATED else None
    return View(
        place=finding.place,
        shows=(twin, finding.place) if twin else _beside(finding.place, len(readings)),
        title=f"Scan {finding.place}: {finding.fault}",
        reason=finding.reason,
        same=twin is not None,
    )


def _jump_views(readings: Sequence[Reading]) -> list[View]:
    """Where the printed numbers do not count up with the pages, although the check found no fault."""
    numbered = [(r.place, r.number) for r in readings if r.number is not None]
    return [
        View(
            place=place,
            shows=tuple(range(before, place + 1))[-WIDEST_VIEW:],
            title=f"Printed {last} to {number}",
            reason=f"The printed numbers go from {last} to {number}"
            + (
                f", but the writing carries on into scan {place}."
                if readings[place - 1].carries_on
                else ". No other reading shows a fault here."
            ),
        )
        for (before, last), (place, number) in pairwise(numbered)
        if number - last != place - before
    ]


def _beside(place: int, count: int) -> tuple[int, ...]:
    """The page with the one before it. The first page is shown with the one after it."""
    return (place - 1, place) if place > 1 else (1, 2)[:count]


def _answers(reading: Reading) -> list[tuple[str, str]]:
    def said(answer: bool | None) -> str:
        return "Could not tell" if answer is None else "Yes" if answer else "No"

    answers = [
        ("Printed number", "None seen" if reading.number is None else str(reading.number)),
        ("Starts a new answer", said(reading.starts_answer)),
        ("Carries on from the scan before", "First scan" if reading.place == 1 else said(reading.carries_on)),
        ("Can be read", said(reading.readable)),
    ]
    return [*answers, ("Looks the same as", f"Scan {reading.repeats}")] if reading.repeats else answers


def _picture(sheet: Sheet, documents: Path, masks: Masks) -> dict[str, str | int]:
    page: Image.Image = masked_page(sheet, documents, masks)
    file = BytesIO()
    page.save(file, "WEBP", quality=72)
    return {"data": b64encode(file.getvalue()).decode(), "width": page.width, "height": page.height}
