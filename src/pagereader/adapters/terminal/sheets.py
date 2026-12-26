"""The pages of the book as small sheets, each with its printed number in the top right corner."""

from collections.abc import Collection, Sequence
from enum import Enum
from math import ceil
from typing import ClassVar, NamedTuple

from textual import events
from textual.binding import Binding, BindingType
from textual.content import Content
from textual.geometry import Region, Size
from textual.message import Message
from textual.reactive import reactive
from textual.widget import Widget

from ...application.book_check import Seen
from .watching import place_now

GAP = 2
"""Columns between two sheets."""
WIDE, HIGH = 6, 3
"""The smallest sheet with its page under it."""
FLAT = 2
"""The height of a sheet that has its page in the lower edge, for a long book or a small window."""
HIGHEST = 9


class Mark(Enum):
    """The edge of a sheet: what it is made of, clockwise from the upper left corner, and its colour. The
    first differs too, so every mark can be told without colours."""

    WAITS = ("┌╌┐╎┘╌└╎", "$secondary")
    NOW = ("┏━┓┃┛━┗┃", "$primary")
    READ = ("┌─┐│┘─└│", "")
    LOOK = ("▗▄▖▌▘▀▝▐", "$error")


class Grid(NamedTuple):
    columns: int
    wide: int
    high: int
    lines: int
    """From one row of sheets to the next: the sheet, its page, and an empty line if there is room."""


def grid(count: int, width: int, height: int) -> Grid:
    """The largest upright sheets that all fit. If none do, the flat ones, and the person scrolls."""

    def fitting(columns: int) -> Grid:
        wide, lines = (width + GAP) // columns - GAP, height // ceil(count / columns)
        high = min(lines - 1, wide * 7 // 8, HIGHEST)
        return Grid(columns, min(wide, max(WIDE, high * 7 // 5)), high, min(lines, high + 2))

    most = max(1, (width + GAP) // (WIDE + GAP))
    tried = [fitting(columns) for columns in range(1, min(most, count) + 1)]
    good = [each for each in tried if each.wide >= WIDE and each.high >= HIGH]
    lines = min(max(height // ceil(count / most), FLAT), FLAT + 1)
    return max(good, key=lambda each: each.wide * each.high, default=Grid(most, WIDE, FLAT, lines))


def progress_marks(pages: Sequence[Seen]) -> list[Mark]:
    now = place_now(pages)
    return [Mark.NOW if page.place == now else Mark.WAITS if page.waits else Mark.READ for page in pages]


def result_marks(pages: Sequence[Seen], flagged: Collection[int]) -> list[Mark]:
    return [Mark.LOOK if page.place in flagged else Mark.READ for page in pages]


class Sheets(Widget, can_focus=True):
    """All pages. With `chosen` a person can choose one of them."""

    DEFAULT_CSS = "Sheets { height: auto; padding: 0 2; }"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("left", "move(-1, 0)", show=False),
        Binding("right", "move(1, 0)", show=False),
        Binding("up,k", "move(0, -1)", show=False),
        Binding("down,j", "move(0, 1)", show=False),
        Binding("home", "go(1)", show=False),
        Binding("end", "go(-1)", show=False),
    ]

    chosen: reactive[int | None] = reactive(None)

    class Chosen(Message):
        def __init__(self, place: int) -> None:
            super().__init__()
            self.place = place

    def __init__(self, pages: Sequence[Seen], marks: Sequence[Mark], chosen: int | None = None) -> None:
        super().__init__()
        self._pages, self._marks = pages, marks
        self._grid = Grid(1, WIDE, FLAT, FLAT)
        self.can_focus = chosen is not None
        self.set_reactive(Sheets.chosen, chosen)

    def show(self, pages: Sequence[Seen], marks: Sequence[Mark]) -> None:
        self._pages, self._marks = pages, marks
        self.refresh()
        if now := place_now(pages):
            self._keep_in_view(now)

    def get_content_height(self, container: Size, viewport: Size, width: int) -> int:
        self._grid = grid(len(self._pages), width, container.height)
        return ceil(len(self._pages) / self._grid.columns) * self._grid.lines

    def render(self) -> Content:
        columns = self._grid.columns
        sheets = [
            _sheet(page, mark, page.place == self.chosen, self._grid)
            for page, mark in zip(self._pages, self._marks, strict=True)
        ]
        rows = [sheets[at : at + columns] for at in range(0, len(sheets), columns)]
        gap = Content(" " * GAP)
        return Content("\n").join(gap.join(line) for row in rows for line in zip(*row, strict=True))

    def watch_chosen(self, place: int | None) -> None:
        if place is not None:
            self._keep_in_view(place)
            self.post_message(self.Chosen(place))

    def action_move(self, across: int, down: int) -> None:
        place = (self.chosen or 1) + across + down * self._grid.columns
        if 1 <= place <= len(self._pages):
            self.chosen = place

    def action_go(self, place: int) -> None:
        self.chosen = place if place > 0 else len(self._pages)

    def on_click(self, event: events.Click) -> None:
        if self.chosen is None or (at := event.get_content_offset(self)) is None:
            return
        column, row = at.x // (self._grid.wide + GAP), at.y // self._grid.lines
        place = row * self._grid.columns + column + 1
        if column < self._grid.columns and place <= len(self._pages):
            self.chosen = place

    def _keep_in_view(self, place: int) -> None:
        def scroll() -> None:
            top = (place - 1) // self._grid.columns * self._grid.lines
            if isinstance(self.parent, Widget):
                self.parent.scroll_to_region(Region(0, top, 1, self._grid.lines), animate=False)

        self.call_after_refresh(scroll)


def _sheet(page: Seen, mark: Mark, chosen: bool, size: Grid) -> list[Content]:
    """The lines of one sheet. The one being read or chosen has a thick edge."""
    flat, look = size.high == FLAT, mark is Mark.LOOK
    edge, colour = (Mark.NOW if chosen else mark).value
    if flat and look and not chosen:  # the numbers stand in the edge, so it is a line
        edge = Mark.READ.value[0]
    corner, top, right_corner, right, low_right, low, low_left, left = (*edge,)
    inside = size.wide - 2
    number = f"{page.number or '':{top if flat else ' '}>{inside - look}}"
    first = ("!" if look else "") + number
    if flat:
        lines = [
            Content.styled(corner + first + right_corner, colour),
            Content.styled(f"{low_left}{page.place:{low}<{inside}}{low_right}", colour),
        ]
    else:
        fill = "reverse $error" if look else ""
        lines = [
            Content.styled(corner + top * inside + right_corner, colour),
            *(
                Content.assemble((left, colour), (written, fill), (right, colour))
                for written in (first, *[" " * inside] * (size.high - HIGH))
            ),
            Content.styled(low_left + low * inside + low_right, colour),
            Content.styled(f"{page.place:^{size.wide}}", "bold" if chosen else "$secondary"),
        ]
    return lines + [Content(" " * size.wide)] * (size.lines - len(lines))
