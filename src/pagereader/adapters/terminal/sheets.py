"""All pages of the book as small sheets hanging on lines, each with its printed number in the corner."""

from collections.abc import Collection, Iterable, Sequence
from math import ceil
from typing import ClassVar, NamedTuple

from textual import events, work
from textual.binding import Binding, BindingType
from textual.geometry import Region, Size
from textual.message import Message
from textual.reactive import reactive
from textual.strip import Strip
from textual.widget import Widget

from ...application.book_check import Seen
from .album import Album
from .line import Hung, hang, spread
from .paper import numbered, outlined, ruled
from .pictures import Drawn
from .watching import place_now

GAP = 2
"""The fewest columns between two sheets."""
WIDE, HIGH, HIGHEST = 6, 2, 12
"""Columns and rows of the smallest sheet, and rows of the largest."""
MISSING = {11: "missing", 0: "gone"}
"""What stands on the line where a page is missing, by the columns it needs."""


class Grid(NamedTuple):
    columns: int
    wide: int
    high: int
    lines: int
    """From one line to the next: the line with the numbers, the sheets, an empty row if there is room."""


def grid(count: int, width: int, height: int, shape: float) -> Grid:
    """The largest sheets that all fit. If none do, the smallest ones, and the person scrolls.

    `shape` is the width of a page over its height, both in cells.
    """

    def fitting(columns: int) -> Grid:
        lines, room = height // ceil(count / columns), (width + GAP) // columns - GAP
        high = min(lines - 1, max(HIGH, round(room / shape)), HIGHEST)
        return Grid(columns, min(room, max(WIDE, round(high * shape))), high, min(lines, high + 2))

    most = max(1, (width + GAP) // (WIDE + GAP))
    tried = [fitting(columns) for columns in range(1, min(most, count) + 1)]
    good = [each for each in tried if each.high >= HIGH and each.wide >= WIDE]
    return max(good, key=lambda each: each.wide * each.high, default=Grid(most, WIDE, HIGH, HIGH + 1))


class Sheets(Widget, can_focus=True):
    """With `chosen` a person can choose one of the pages."""

    DEFAULT_CSS = "Sheets { height: auto; }"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("left", "move(-1, 0)", show=False),
        Binding("right", "move(1, 0)", show=False),
        Binding("up,k", "move(0, -1)", show=False),
        Binding("down,j", "move(0, 1)", show=False),
        Binding("home", "go(1)", show=False),
        Binding("end", "go(-1)", show=False),
        Binding("enter", "open", show=False),
    ]

    chosen: reactive[int | None] = reactive(None, repaint=False)

    class Chosen(Message):
        def __init__(self, place: int) -> None:
            super().__init__()
            self.place = place

    class Opened(Chosen):
        pass

    def __init__(
        self,
        album: Album,
        pages: Sequence[Seen],
        *,
        look: Collection[int] = (),
        missing: Collection[int] = (),
        chosen: int | None = None,
    ) -> None:
        """`missing`: the pages that have the place of a missing one before them."""
        super().__init__()
        self._album, self._pages, self._look = album, list(pages), look
        self._places: list[int | None] = []
        for page in pages:
            self._places += [None, page.place] if page.place in missing else [page.place]
        self._shape: float | None = None
        self._grid = Grid(1, WIDE, HIGH, HIGH + 1)
        self._drawn: dict[int, Drawn] = {}
        self._drawing = False
        self._strips: dict[int, list[Strip]] = {}
        self.can_focus = chosen is not None
        self.set_reactive(Sheets.chosen, chosen)

    def on_mount(self) -> None:
        self._measure()

    @work
    async def _measure(self) -> None:
        # The first page may be a cover of another size.
        self._shape = await self._album.shape(len(self._pages) // 2 + 1)
        self.refresh(layout=True)

    def on_unmount(self) -> None:
        self._album.forget(self._drawn.values())

    def show(self, pages: Sequence[Seen]) -> None:
        now, before = place_now(pages), place_now(self._pages)
        new = [one.place for one, other in zip(pages, self._pages, strict=True) if one != other]
        self._pages = list(pages)
        self._changed([*new, *(page for page in (now, before) if page)])
        self._draw_missing()
        if now:
            self._keep_in_view(now)

    def get_content_height(self, container: Size, viewport: Size, width: int) -> int:
        if self._shape is None:
            return container.height
        fits = grid(len(self._places), width, container.height, self._shape * self._album.ratio)
        if fits != self._grid:
            self._grid = fits
            self._album.forget(self._drawn.values())
            self._drawn.clear()
        self._strips.clear()
        self.call_after_refresh(self._draw_missing)
        return ceil(len(self._places) / fits.columns) * fits.lines

    def notify_style_update(self) -> None:
        super().notify_style_update()
        self._strips.clear()

    def render_line(self, y: int) -> Strip:
        line, row = divmod(y, self._grid.lines)
        if self._shape is None or line * self._grid.columns >= len(self._places):
            return Strip.blank(self.size.width, self.rich_style)
        if line not in self._strips:
            self._strips[line] = self._line(line)
        strips = self._strips[line]
        strip = strips[row] if row < len(strips) else Strip([])
        return strip.crop_extend(0, self.size.width, self.rich_style)

    def _line(self, line: int) -> list[Strip]:
        columns = self._grid.columns
        hung = [self._hung(place) for place in self._places[line * columns :][:columns]]
        wide, starts = self._grid.wide, self._starts  # the last line may not be full
        places = [(at + (wide - each.wide) // 2, each) for at, each in zip(starts, hung, strict=False)]
        return hang(places, self._grid.high, self.size.width, self.app.current_theme, below=False)

    @property
    def _starts(self) -> list[int]:
        """The columns where the sheets of a line begin."""
        columns, wide, *_ = self._grid
        width = self.size.width - (not self.app.current_theme.dark)  # room for the shadow of the last one
        return spread(min(width, columns * (wide + 3 * GAP)), wide, columns)

    def _hung(self, place: int | None) -> Hung:
        _, wide, high, _ = self._grid
        if place is None:
            return Hung(next(said for least, said in MISSING.items() if wide >= least), wide, look=True)
        page = self._pages[place - 1]
        if page.waits:
            return Hung(str(place), wide, now=place == place_now(self._pages))
        light = not self.app.current_theme.dark
        if self.app.no_color:
            rows = outlined(wide, high, page.number)
        else:
            drawn = self._drawn.get(place)
            rows = numbered(drawn.rows if drawn else ruled(wide, high, light=light), page.number, light=light)
        own = Strip(rows[0]).cell_length
        return Hung(str(place), own, rows, look=place in self._look, chosen=place == self.chosen)

    def _changed(self, pages: Iterable[int]) -> None:
        """Only these are drawn again: in some terminals every sheet that is written sends its picture."""
        columns, wide, _, lines = self._grid
        for page in set(pages):
            line, column = divmod(self._places.index(page), columns)
            self._strips.pop(line, None)
            self.refresh(Region(self._starts[column], line * lines, wide + 1, lines))

    def _draw_missing(self) -> None:
        if not self._drawing and self._shape and not self.app.no_color:
            self._drawing = True
            self._draw_all()

    def _next(self) -> int | None:
        """The first page that is read and has no picture yet."""
        read = (page.place for page in self._pages if not page.waits)
        return next((place for place in read if place not in self._drawn), None)

    @work
    async def _draw_all(self) -> None:
        try:
            while page := self._next():
                grid, light = self._grid, not self.app.current_theme.dark
                drawn = await self._album.small(page, grid.wide, grid.high, light=light)
                if grid == self._grid:
                    self._drawn[page] = drawn
                    self._changed([page])
                else:
                    self._album.forget([drawn])
        finally:
            self._drawing = False

    def watch_chosen(self, before: int | None, place: int | None) -> None:
        if place is not None:
            self._changed(page for page in (before, place) if page)
            self._keep_in_view(place)
            self.post_message(self.Chosen(place))

    def action_move(self, across: int, down: int) -> None:
        at = self._places.index(self.chosen or 1) + across + down * self._grid.columns
        if 0 <= at < len(self._places) and self._places[at] is None:
            at += 1 if across + down > 0 else -1
        if 0 <= at < len(self._places):
            self.chosen = self._places[at]

    def action_go(self, place: int) -> None:
        self.chosen = place if place > 0 else len(self._pages)

    def action_open(self) -> None:
        if self.chosen:
            self.post_message(self.Opened(self.chosen))

    def on_click(self, event: events.Click) -> None:
        if self.chosen is None or (offset := event.get_content_offset(self)) is None:
            return
        column = sum(begin <= offset.x for begin in self._starts) - 1
        at = offset.y // self._grid.lines * self._grid.columns + column
        if at < len(self._places) and self._places[at]:
            self.chosen = self._places[at]

    def _keep_in_view(self, place: int) -> None:
        def scroll() -> None:
            top = self._places.index(place) // self._grid.columns * self._grid.lines
            if isinstance(self.parent, Widget):
                self.parent.scroll_to_region(Region(0, top, 1, self._grid.lines), animate=False)

        self.call_after_refresh(scroll)
