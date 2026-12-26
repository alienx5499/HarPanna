"""The third tab: a table with everything that was read, and the page of the chosen row."""

from textual.app import ComposeResult
from textual.containers import Container, Vertical
from textual.content import Content
from textual.widgets import OptionList, Static

from ...domain.books import ANOTHER_HAND, Reading
from ..book_page import readable
from .album import Album
from .choice import MARGIN, Choice
from .pages_view import PagesView
from .result import OpenPage
from .watching import CheckedBook

COLUMNS = ("Page", "Printed", "Handwriting", "Same as", "Readable")
NUMBERS = 2
"""The first columns have their numbers below each other."""
SCALE, MOST = 10, 3.2
"""Columns of the bar for the handwriting, and the number at its right end."""
LIMIT = round(SCALE * ANOTHER_HAND / MOST)


class WhatWasRead(Container):
    DEFAULT_CSS = """
    WhatWasRead #columns { color: $secondary; text-wrap: nowrap; }
    WhatWasRead Choice { height: 1fr; }
    WhatWasRead #hand { margin: 1 0 0 2; color: $secondary; }
    """

    def __init__(self, book: CheckedBook, album: Album) -> None:
        super().__init__(classes="split")
        self._readings, self._flagged = book.checked.readings, book.checked.flagged
        self._pages = PagesView(album)

    def compose(self) -> ComposeResult:
        cells = [_cells(reading, reading.place in self._flagged) for reading in self._readings]
        widths = [max(len(cell) for cell in column) for column in zip(_HEAD, *cells, strict=True)]
        with Vertical(classes="left"):
            yield Static(Content.assemble(" " * MARGIN, _row(_HEAD, widths)), id="columns")
            yield Choice([_row(row, widths) for row in cells])
            yield Static(f"Handwriting: 1 is usual, more than {ANOTHER_HAND} may be another hand", id="hand")
        yield self._pages

    def on_option_list_option_highlighted(self, message: OptionList.OptionHighlighted) -> None:
        self._pages.show([message.option_index + 1], self._flagged)

    def on_option_list_option_selected(self, message: OptionList.OptionSelected) -> None:
        self.post_message(OpenPage(message.option_index + 1))


_HEAD = tuple(map(Content, COLUMNS))


def _cells(reading: Reading, look: bool) -> tuple[Content, ...]:
    return (
        Content.styled(str(reading.place), "bold $error" if look else ""),
        Content(str(reading.number or "none")),
        _hand(reading.strangeness, look),
        Content(f"page {reading.repeats}" if reading.repeats else ""),
        Content(readable(reading)),
    )


def _hand(strangeness: float | None, look: bool) -> Content:
    """The number, and a bar with a mark where the hand of another person begins."""
    if strangeness is None:
        return Content("")
    full = min(SCALE, round(SCALE * strangeness / MOST))
    bar = "━" * full + " " * (SCALE - full)
    colour = "$error" if look and strangeness > ANOTHER_HAND else "$secondary"
    return Content.assemble(
        f"{strangeness:.1f} ", (bar[:LIMIT], colour), ("┊", "$secondary"), (bar[LIMIT:], colour)
    )


def _row(cells: tuple[Content, ...], widths: list[int]) -> Content:
    parts = []
    for column, (cell, width) in enumerate(zip(cells[:-1], widths, strict=False)):
        room = Content(" " * (width - len(cell)))
        parts.append(room + cell if column < NUMBERS else cell + room)
    return Content("  ").join([*parts, cells[-1]])
