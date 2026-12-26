"""The three tabs with the result: what to look at, every page, and what was read."""

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.widgets import OptionList, Static

from ...application.book_check import Seen
from ...domain.books import Finding, Reading
from ..book_page import answers, beside, readable, to_look_at
from .choice import Choice
from .pages_view import DrawPage, PagesView
from .sheets import Sheets, result_marks
from .watching import CheckedBook


class Result(Vertical):
    """The verdict, the findings, and the pages of the chosen one side by side."""

    DEFAULT_CSS = """
    Result Static { padding: 0 2; }
    Result #verdict { text-style: bold; color: $success; margin-bottom: 1; }
    Result #verdict.hold { color: $error; }
    Result #notes { margin-bottom: 1; }
    Result Choice { max-height: 25%; margin-bottom: 1; }
    Result PagesView { height: 1fr; margin: 0 2; }
    """

    def __init__(self, book: CheckedBook, draw: DrawPage) -> None:
        super().__init__()
        self._book, self._flagged = book, book.checked.flagged
        self._views = to_look_at(book.checked)
        self._reason = Static(id="reason", markup=False)
        self._pages = PagesView(draw)

    def compose(self) -> ComposeResult:
        hold = "hold" if self._book.checked.findings else ""
        yield Static(self._book.said[0].rstrip("."), id="verdict", classes=hold)
        if self._book.notes:
            yield Static("\n".join(self._book.notes), id="notes", markup=False)
        if self._views:
            yield Choice([Content(view.title) for view in self._views])
            yield self._reason
        yield self._pages

    def on_mount(self) -> None:
        if not self._views:
            self._pages.show(beside(1, len(self._book.checked.readings)), ())

    def on_option_list_option_highlighted(self, message: OptionList.OptionHighlighted) -> None:
        view = self._views[message.option_index]
        self._reason.update(view.reason)
        self._pages.show(view.shows, self._flagged)


class EveryPage(Vertical):
    """All pages as sheets, and below them what is known about the chosen one."""

    DEFAULT_CSS = """
    EveryPage VerticalScroll { height: 50%; margin-bottom: 1; scrollbar-size-vertical: 0; }
    EveryPage Horizontal { height: 1fr; }
    EveryPage #about { width: 44; padding: 0 2; }
    EveryPage PagesView { height: 1fr; margin-right: 2; }
    """

    def __init__(self, book: CheckedBook, draw: DrawPage) -> None:
        super().__init__()
        self._checked, self._flagged = book.checked, book.checked.flagged
        pages = [Seen(reading.place, reading.number, waits=False) for reading in book.checked.readings]
        self._sheets = Sheets(pages, result_marks(pages, self._flagged), chosen=1)
        self._about = Static(id="about")
        self._pages = PagesView(draw)

    def compose(self) -> ComposeResult:
        with VerticalScroll(can_focus=False):
            yield self._sheets
        with Horizontal():
            yield self._about
            yield self._pages

    def on_mount(self) -> None:
        self._show(1)

    def on_sheets_chosen(self, message: Sheets.Chosen) -> None:
        self._show(message.place)

    def _show(self, place: int) -> None:
        findings = [finding for finding in self._checked.findings if place in finding.places]
        self._about.update(_about(self._checked.readings[place - 1], findings))
        self._pages.show(beside(place, len(self._checked.readings)), self._flagged)


def _about(reading: Reading, findings: list[Finding]) -> Content:
    lines = [Content(f"Page {reading.place}")]
    for finding in findings:
        fault = finding.fault.shown
        lines.append(Content.assemble((f"{fault[0].upper()}{fault[1:]}", "$error"), f". {finding.reason}"))
    told = [Content.assemble((f"{label}: ", "$secondary"), answer) for label, answer in answers(reading)]
    return Content("\n").join([*lines, Content(""), *told])


COLUMNS = ("Page", "Printed", "Handwriting", "Same as", "Readable")
NUMBERS = 3
"""The first columns have their numbers below each other."""


class WhatWasRead(Vertical):
    """One row for each page."""

    DEFAULT_CSS = """
    WhatWasRead #columns { padding: 0 4; color: $secondary; text-wrap: nowrap; }
    WhatWasRead Choice { height: 1fr; }
    WhatWasRead #hand { padding: 0 2; margin-top: 1; color: $secondary; }
    """

    def __init__(self, book: CheckedBook) -> None:
        super().__init__()
        self._readings, self._flagged = book.checked.readings, book.checked.flagged

    def compose(self) -> ComposeResult:
        cells = [_cells(reading) for reading in self._readings]
        widths = [max(map(len, column)) for column in zip(COLUMNS, *cells, strict=True)]
        yield Static(_row(COLUMNS, widths), id="columns")
        yield Choice(
            [
                Content.assemble(("! " if place in self._flagged else "  ", "$error"), _row(row, widths))
                for place, row in enumerate(cells, start=1)
            ]
        )
        yield Static("Handwriting: 1 is usual, a higher number differs more", id="hand")


def _cells(reading: Reading) -> tuple[str, ...]:
    hand = "" if reading.strangeness is None else f"{reading.strangeness:.1f}"
    same = f"page {reading.repeats}" if reading.repeats else ""
    return str(reading.place), str(reading.number or "none"), hand, same, readable(reading)


def _row(cells: tuple[str, ...], widths: list[int]) -> str:
    return "  ".join(
        cell.rjust(width) if column < NUMBERS else cell.ljust(width)
        for column, (cell, width) in enumerate(zip(cells, widths, strict=True))
    ).rstrip()
