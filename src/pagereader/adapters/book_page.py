"""The screen for one checked book: can it go to a marker, and if not, which page to look at and why."""

from base64 import b64encode
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial
from io import BytesIO
from pathlib import Path

from PIL import Image

from ..application.preparation import AT_ONCE
from ..domain.books import CheckedScan, Fault, Finding, Reading, Sheet
from ..domain.errors import CannotContinue
from ..domain.page_numbers import odd_steps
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
    where: str = ""
    same: bool = False
    """The pages are two copies."""


def book_page(
    title: str,
    checked: CheckedScan,
    documents: Path,
    masks: Masks | None,
    *,
    published: bool,
    notes: Sequence[str] = (),
) -> str:
    """One HTML file with everything inside. It holds page pictures, so it stays on this machine.

    Without masks nobody has looked for names, and the screen says that they are not covered.
    `published` tells whether the documents are published ones, so that a fault can already be in the file.
    """
    sheets, readings = checked.scan.sheets, checked.readings
    if not sheets or [r.place for r in readings] != list(range(1, len(sheets) + 1)):
        raise CannotContinue(
            f"{checked.scan.id} needs one reading for each of its {len(sheets)} pages, in order."
        )
    views = to_look_at(checked)
    with ThreadPoolExecutor(AT_ONCE) as pool:  # packing them one by one takes seconds
        pictures = pool.map(partial(_picture, documents=documents, masks=masks), sheets)
    return template("book_page.html").render(
        title=title,
        findings=views if checked.findings else [],
        published=published and checked.scan.as_published,
        covered=masks is not None,
        notes=notes,
        jumps=[] if checked.findings else views,
        pages=[
            {
                "reading": reading,
                "shows": beside(reading.place, len(sheets)),
                "answers": answers(reading),
                "picture": picture,
            }
            for reading, picture in zip(readings, pictures, strict=True)
        ],
        flagged=checked.flagged,
    )


def to_look_at(checked: CheckedScan) -> list[Spread]:
    """The findings. A book without any has the odd steps in its printed numbers instead, if there are any."""
    return [_spread(each, checked.readings) for each in checked.findings] or _jumps(checked.readings)


def _spread(finding: Finding, readings: Sequence[Reading]) -> Spread:
    place, twin = finding.place, None
    shows = beside(place, len(readings))
    if finding.fault is Fault.REPEATED:
        twin = readings[place - 1].repeats
        shows = (twin, place) if twin else shows
    elif finding.fault is Fault.MISSING:
        shows = _across(finding)
    elif finding.since:
        shows = tuple(finding.places)[-WIDEST_VIEW:]
    return Spread(
        place=place,
        shows=shows,
        title=f"{finding.where.capitalize()}: {finding.fault.shown}",
        reason=finding.reason,
        where=finding.where,
        same=twin is not None,
    )


def _jumps(readings: Sequence[Reading]) -> list[Spread]:
    """The odd steps in the printed numbers that the check let pass, so that a person knows it saw them."""
    return [
        Spread(
            place=after.place,
            shows=tuple(range(before.place, after.place + 1))[-WIDEST_VIEW:],
            title=f"Printed {before.number} to {after.number}",
            reason=f"The printed numbers go from {before.number} to {after.number}. "
            "No other reading shows a fault here.",
        )
        for before, after in odd_steps(readings)
    ]


def _across(finding: Finding) -> tuple[int, ...]:
    """The page before the stretch, if there is one, then the last pages of it."""
    first = finding.places[0]
    return (*range(max(1, first - 1), first), *finding.places[-WIDEST_VIEW:])


def beside(place: int, count: int) -> tuple[int, ...]:
    """The page with the one before it. The first page is shown with the one after it."""
    return (place - 1, place) if place > 1 else (1, 2)[:count]


def readable(reading: Reading) -> str:
    if reading.no_answer and reading.sharp:
        return "No answer is written on it"
    return {True: "Yes", False: "No", None: "Could not tell"}[reading.readable]


def answers(reading: Reading) -> list[tuple[str, str]]:
    """What was read on one page, each with its label."""
    told = [
        ("Printed number", "None seen" if reading.number is None else str(reading.number)),
        ("Sharp and the right way up", readable(reading)),
    ]
    if reading.number_from_below is not None:
        told.append(("Printed number after turning it", str(reading.number_from_below)))
    if reading.strangeness is not None:
        told.append(("Handwriting differs", f"{reading.strangeness:.1f} times the usual"))
    return [*told, ("Looks the same as", f"Page {reading.repeats}")] if reading.repeats else told


def _picture(sheet: Sheet, documents: Path, masks: Masks | None) -> dict[str, str | int]:
    page: Image.Image = masked_page(sheet, documents, masks)
    file = BytesIO()
    page.save(file, "WEBP", quality=72)
    return {"data": b64encode(file.getvalue()).decode(), "width": page.width, "height": page.height}
