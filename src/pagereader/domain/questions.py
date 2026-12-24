"""The four things asked about each page of a scan: what the reader sees, the question, and what it means."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from .answers import Answer, Question
from .books import Scan, Sheet
from .pages import Region

NUMBER = Question(
    "This is the top strip of a scanned exam answer book page. Read only the small printed page number. "
    "If no printed page number is visible, answer: none.",
    limit=6,
)
STARTS_ANSWER = Question(
    "This is the top part of one page of a handwritten exam answer book. Does the first handwritten line "
    "start a new answer, with a question number written beside it or a section heading above it? "
    "Answer yes or no.",
    limit=3,
)
CARRIES_ON = Question(
    "The picture shows the bottom of one page of a handwritten exam answer book, a red line, and the top of "
    "another page. Does the writing below the red line follow on directly from the last line above the red "
    "line, with nothing missing in between? Answer yes, no or cannot tell, then give the reason in one "
    "sentence.",
    limit=3,
)
READABLE = Question(
    "This is one scanned page of a handwritten exam answer book. Is the page upright and sharp enough that a "
    "teacher can read the handwriting? Answer yes or no.",
    limit=3,
)

LEAST_SURE = 0.5
"""A yes or no less likely than this means "could not tell". Set while building, on pages already seen."""


@dataclass(frozen=True)
class View:
    """What a reader sees and what it is asked about it."""

    regions: tuple[Region, ...]
    question: Question


@dataclass(frozen=True)
class PlaceViews:
    """Everything that is asked about one place in a scan."""

    number: View
    starts_answer: View
    carries_on: View | None
    """None at the first place, which has no page before it."""
    readable: View

    def __iter__(self) -> Iterator[View]:
        yield from (self.number, self.starts_answer, self.readable)
        if self.carries_on:
            yield self.carries_on


def views(scan: Scan) -> list[PlaceViews]:
    """The views of each place, in the order of the scan."""
    return [
        PlaceViews(
            number=View((_band(sheet, 0, 0.26),), NUMBER),
            starts_answer=View((_band(sheet, 0, 0.34),), STARTS_ANSWER),
            carries_on=View((_band(before, 0.5, 1), _band(sheet, 0.04, 0.54)), CARRIES_ON)
            if before
            else None,
            readable=View((_band(sheet, 0, 1),), READABLE),
        )
        for before, sheet in zip((None, *scan.sheets), scan.sheets, strict=False)
    ]


def page_number(answer: Answer) -> int | None:
    """An answer book has fewer than 100 pages, so a longer number was read from something else."""
    found = re.fullmatch(r"([1-9][0-9]?)\.?", answer.text.strip())
    return int(found[1]) if found else None


def yes_or_no(answer: Answer) -> bool | None:
    """The first word decides, when the reader was sure enough of it."""
    word = re.match(r"\W*(\w*)", answer.text)
    said = {"yes": True, "no": False}.get(word[1].casefold()) if word else None
    return said if answer.tokens and answer.tokens[0].probability >= LEAST_SURE else None


def _band(sheet: Sheet, top: float, bottom: float) -> Region:
    return Region(sheet.document, sheet.page, (top, bottom), sheet.damage)
