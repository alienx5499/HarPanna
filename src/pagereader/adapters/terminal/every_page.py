"""The second tab: all pages, and the chosen one large with what is known about it."""

from textual.app import ComposeResult
from textual.containers import Container, Vertical, VerticalScroll
from textual.content import Content
from textual.geometry import Size
from textual.widgets import Static

from ...application.book_check import Seen
from ...domain.books import Finding, Reading
from ..book_page import answers
from .album import Album
from .pages_view import PagesView
from .result import OpenPage, before_gap
from .sheets import Sheets
from .watching import CheckedBook

ABOUT, ABOUT_WIDE = 9, 5
"""Rows kept free for what is known about the page, the second below the sheets, where the lines are long."""


class EveryPage(Container):
    DEFAULT_CSS = """
    EveryPage VerticalScroll { scrollbar-size-vertical: 0; }
    EveryPage PagesView { height: auto; }
    EveryPage #about { height: auto; margin-top: 1; }
    """

    def __init__(self, book: CheckedBook, album: Album) -> None:
        super().__init__(classes="split")
        self._checked, self._flagged = book.checked, book.checked.flagged
        pages = [Seen(reading.place, reading.number, waits=False) for reading in book.checked.readings]
        missing = {before_gap(finding) for finding in book.checked.findings} - {None}
        self._sheets = Sheets(
            album, pages, look=self._flagged, missing={page for page in missing if page}, chosen=1
        )
        self._about = Static(id="about")
        self._pages = PagesView(album, self._room)

    def compose(self) -> ComposeResult:
        with VerticalScroll(can_focus=False, classes="left"):
            yield self._sheets
        with Vertical(classes="right") as self._right:
            yield self._pages
            yield self._about

    def _room(self) -> Size:
        width, height = self._right.size
        return Size(width, height - (ABOUT if width < self.size.width else ABOUT_WIDE))

    def on_mount(self) -> None:
        self._show(1)

    def on_sheets_opened(self, message: Sheets.Opened) -> None:
        self.post_message(OpenPage(message.place))

    def on_sheets_chosen(self, message: Sheets.Chosen) -> None:
        self._show(message.place)

    def _show(self, place: int) -> None:
        findings = [finding for finding in self._checked.findings if place in finding.places]
        self._about.update(_about(self._checked.readings[place - 1], findings))
        self._pages.show([place], self._flagged)


def _about(reading: Reading, findings: list[Finding]) -> Content:
    lines = []
    for finding in findings:
        fault = finding.fault.shown
        said = f"{fault[0].upper()}{fault[1:]}"
        lines.append(Content.assemble((said, "bold $error"), f". {finding.reason}"))
    told = [Content.assemble((f"{label}  ", "$secondary"), answer) for label, answer in answers(reading)]
    return Content("\n").join([*lines, *told])
