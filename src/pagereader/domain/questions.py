"""What is asked about each page of a scan: what the reader sees, the question, and what the answer means."""

import re
from dataclasses import dataclass, replace
from typing import NamedTuple

from .answers import Answer, Question
from .books import Scan, Sheet
from .handwriting import CLEAR_INK, Hand
from .pages import Region

NUMBER = Question(
    "This is the top strip of a scanned exam answer book page. Read only the small printed page number. "
    "If no printed page number is visible, answer: none.",
    limit=6,
)
READABLE = Question(
    "This is one scanned page of a handwritten exam answer book. Is the page upright and sharp enough that a "
    "teacher can read the handwriting? Answer yes or no.",
    limit=3,
)
KIND = Question(
    "What is on this scanned page? Answer with one word: map, graph, writing or empty.",
    limit=4,
)

LEAST_SURE = 0.6
"""A yes or no less likely than this means "could not tell". Set while building, on pages already seen."""


@dataclass(frozen=True)
class View:
    """What a reader sees and what it is asked about it."""

    regions: tuple[Region, ...]
    question: Question


class PlaceViews(NamedTuple):
    """Everything that can be asked about one place in a scan. The last two only when in doubt."""

    number: View
    readable: View
    kind: View
    number_from_below: View


def in_doubt(place: PlaceViews, number: int | None, readable: bool | None) -> list[View]:
    """What to ask next. A map or a graph sheet may be called unreadable, and an upside-down page readable."""
    kind = [place.kind] if readable is False else []
    return [*kind, place.number_from_below] if number is None else kind


def views(scan: Scan) -> list[PlaceViews]:
    """The views of each place, in the order of the scan."""
    return [
        PlaceViews(
            number=View((_band(sheet, 0, 0.26),), NUMBER),
            readable=View((_band(sheet, 0, 1),), READABLE),
            kind=View((_band(sheet, 0, 1),), KIND),
            number_from_below=View((replace(_band(sheet, 0, 0.26), from_below=True),), NUMBER),
        )
        for sheet in scan.sheets
    ]


def page_number(answer: Answer) -> int | None:
    """An answer book has fewer than 100 pages, so a longer number was read from something else."""
    found = re.fullmatch(r"([1-9][0-9]?)\.?", answer.text.strip())
    return int(found[1]) if found else None


def has_no_answer(kind: Answer, hand: Hand | None) -> bool:
    """A map, a graph sheet, or a page with a few marks. It is not unreadable: nobody wrote an answer on it.

    A blurred page is called empty too, but it has no clear ink.
    """
    word = kind.text.strip(" .\n").casefold()
    return word in ("map", "graph") or (word == "empty" and hand is not None and hand.ink >= CLEAR_INK)


def yes_or_no(answer: Answer) -> bool | None:
    """The first word decides, when the reader was sure enough of it."""
    word = re.match(r"\W*(\w*)", answer.text)
    said = {"yes": True, "no": False}.get(word[1].casefold()) if word else None
    return said if answer.tokens and answer.tokens[0].probability >= LEAST_SURE else None


def _band(sheet: Sheet, top: float, bottom: float) -> Region:
    return Region(sheet.document, sheet.page, (top, bottom), sheet.damage)
