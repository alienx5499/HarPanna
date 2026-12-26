"""Pages hanging on the line, as large as they fit."""

from collections.abc import Callable, Collection, Sequence

from textual import work
from textual.geometry import Size
from textual.strip import Strip
from textual.widget import Widget

from .album import Album
from .line import Hung, hang

GAP = 3
"""Cells between pages."""
MOST = 3
"""Pages at once."""
LOWEST, LOWEST_SHARP = 8, 4
"""Rows of picture. Below this a page is a smudge, so fewer pages are shown, or none."""
EMPTY = 11
"""Columns of the place of a missing page."""
MISSING = "missing"

type Place = int | None
"""The page that hangs there. None is the place of a missing page."""


def arranged(shapes: Sequence[float], width: int, height: int, ratio: float) -> tuple[bool, int]:
    """Whether the pages hang beside each other or below each other, and how many rows each gets that way."""
    count = len(shapes)
    beside = min(height - 2, int((width - GAP * (count - 1)) / (ratio * sum(shapes))))
    below = min(height // count - 2, int(width / (ratio * max(shapes))))
    return beside >= below, max(beside, below)


def _centred(line: Sequence[Hung], width: int) -> list[tuple[int, Hung]]:
    begin, places = (width - sum(each.wide + GAP for each in line) + GAP) // 2, []
    for each in line:
        places.append((max(0, begin), each))
        begin += each.wide + GAP
    return places


class PagesView(Widget):
    """Without `room` the pages get all of the widget. With it the widget gets as high as its pages."""

    def __init__(self, album: Album, room: Callable[[], Size] | None = None) -> None:
        super().__init__()
        self._album, self._room = album, room
        self._places: tuple[Place, ...] = ()
        self._look: frozenset[int] = frozenset()
        self._strips: list[Strip] = []
        self._filled: Size | None = None
        """The space the strips were made for."""

    def show(self, places: Sequence[Place], look: Collection[int]) -> None:
        """Up to three pages. Those to look at get red pegs."""
        self._places, self._look = tuple(places), frozenset(look)
        self._changed()

    def on_resize(self) -> None:
        if self._space != self._filled:
            self._changed()

    @property
    def _space(self) -> Size:
        return self._room() if self._room else self.size

    def get_content_height(self, container: Size, viewport: Size, width: int) -> int:
        return max(1, len(self._strips))

    def on_show(self) -> None:
        self._changed()  # While other pages were on the screen, these may have been forgotten.

    def notify_style_update(self) -> None:
        super().notify_style_update()
        if self._strips:
            self._changed()

    def render_line(self, y: int) -> Strip:
        strip = self._strips[y] if y < len(self._strips) else Strip([])
        return strip.crop_extend(0, self.size.width, self.rich_style)

    def _changed(self) -> None:
        if self._places and self.size:
            self._load()

    @work(exclusive=True)
    async def _load(self) -> None:
        """What was shown before stays until everything new is drawn."""
        self._filled = self._space
        shapes = {page: await self._album.shape(page) for page in self._places if page}
        places, below, high = self._fitting(shapes)
        hung = []
        for page in places:
            if page is None:
                hung.append(Hung(MISSING, EMPTY, look=True))
            else:
                wide = max(8, round(high * shapes[page] * self._album.ratio))
                rows = (await self._album.large(page, wide, high)).rows
                hung.append(Hung(self._label(page, wide), wide, rows, look=page in self._look))
        lines = [[each] for each in hung] if below else [hung]
        before, width, theme = len(self._strips), self.size.width, self.app.current_theme
        self._strips = [strip for line in lines for strip in hang(_centred(line, width), high, width, theme)]
        if not hung:
            self._strips = []
        self.refresh(layout=len(self._strips) != before and self._room is not None)

    def _fitting(self, shapes: dict[int, float]) -> tuple[list[Place], bool, int]:
        """The places there is room for, those to look at first, whether below each other, and their rows."""
        lowest = LOWEST_SHARP if self._album.sharp else LOWEST
        first = sorted(self._places, key=lambda page: page is not None and page not in self._look)
        for count in range(min(MOST, len(first)), 0, -1):
            places = sorted(first[:count], key=self._places.index)
            wide = [shapes[page] for page in places if page]
            if not wide:
                continue
            empty = EMPTY + GAP if None in places else 0
            width, height = self._space
            beside, high = arranged(wide, width - empty, height, self._album.ratio)
            if high >= lowest:
                return places, not beside and not empty, high
        return [], False, 0

    def _label(self, page: int, wide: int) -> str:
        """A page to look at says so too, so colour is never the only difference."""
        words = f"page {page}   look here" if page in self._look else f"page {page}"
        return words if len(words) <= wide else str(page)
