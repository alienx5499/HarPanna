"""The screen for one checked book: can it go to a marker, and if not, which page to look at and why."""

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
        published=_is_published(sheets),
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


def _is_published(sheets: Sequence[Sheet]) -> bool:
    """Whether the scan is one published file, page by page, so a fault in it was not made here."""
    # shortcut: a file that lost its last pages passes too, compare the page count if such scans are made.
    return all(sheet == Sheet(sheets[0].document, page) for page, sheet in enumerate(sheets, start=1))


def _finding_view(finding: Finding, readings: Sequence[Reading]) -> View:
    place, twin = finding.place, None
    # The check also finds pages that are sharp but lie on their side or upside down.
    fault = "page blurred or not the right way up" if finding.fault is Fault.UNREADABLE else finding.fault
    shows = _beside(place, len(readings))
    if finding.fault is Fault.REPEATED:
        twin = readings[place - 1].repeats
        shows = (twin, place) if twin else shows
    elif finding.fault is Fault.MISSING:
        shows = _across(place, readings) or shows
    return View(
        place=place,
        shows=shows,
        title=f"Place {place}: {fault}",
        reason=finding.reason,
        same=twin is not None,
    )


def _jump_views(readings: Sequence[Reading]) -> list[View]:
    """Where the printed numbers jump ahead of the pages or go back, although the check found no fault."""
    numbered = [(r.place, r.number) for r in readings if r.number is not None]
    # A number between two that follow each other is in line with them, or was misread. Neither is a jump.
    edges = [
        each
        for i, each in enumerate(numbered)
        if not 0 < i < len(numbered) - 1 or not _follows(numbered[i - 1], numbered[i + 1])
    ]
    return [
        View(
            place=place,
            shows=tuple(range(before, place + 1))[-WIDEST_VIEW:],
            title=f"Printed {last} to {number}",
            reason=f"The printed numbers go from {last} to {number}"
            + (
                f", but the writing carries on into place {place}."
                if readings[place - 1].carries_on
                else ". No other reading shows a fault here."
            ),
        )
        for (before, last), (place, number) in pairwise(edges)
        if not _follows((before, last), (place, number))
    ]


def _follows(before: tuple[int, int], after: tuple[int, int]) -> bool:
    """Whether the printed number goes up by no more than the places between. A page may have none."""
    return 0 < after[1] - before[1] <= after[0] - before[0]


def _across(place: int, readings: Sequence[Reading]) -> tuple[int, ...]:
    """From the last printed number to the place, because maps and graph sheets can lie between the two."""
    numbered = [r.place for r in readings[: place - 1] if r.number is not None]
    return (numbered[-1], *range(numbered[-1] + 1, place)[-2:], place) if numbered else ()


def _beside(place: int, count: int) -> tuple[int, ...]:
    """The page with the one before it. The first page is shown with the one after it."""
    return (place - 1, place) if place > 1 else (1, 2)[:count]


def _answers(reading: Reading) -> list[tuple[str, str]]:
    def said(answer: bool | None) -> str:
        return "Could not tell" if answer is None else "Yes" if answer else "No"

    answers = [
        ("Printed number", "None seen" if reading.number is None else str(reading.number)),
        ("Starts a new answer", said(reading.starts_answer)),
        ("Carries on from the page before", "First page" if reading.place == 1 else said(reading.carries_on)),
        ("Sharp and the right way up", said(reading.readable)),
    ]
    return [*answers, ("Looks the same as", f"Place {reading.repeats}")] if reading.repeats else answers


def _picture(sheet: Sheet, documents: Path, masks: Masks) -> dict[str, str | int]:
    page: Image.Image = masked_page(sheet, documents, masks)
    file = BytesIO()
    page.save(file, "WEBP", quality=72)
    return {"data": b64encode(file.getvalue()).decode(), "width": page.width, "height": page.height}
