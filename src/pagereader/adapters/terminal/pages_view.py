"""Pages of the book drawn in the terminal with half blocks, side by side."""

import textwrap
from collections import OrderedDict
from collections.abc import Callable, Collection, Sequence
from functools import partial

from PIL import Image
from rich.segment import Segment
from rich.style import Style
from textual.strip import Strip
from textual.widget import Widget
from textual.worker import get_current_worker

type DrawPage = Callable[[int], Image.Image]
"""Gives the picture of the page with this number in the scan, counted from 1."""

CORAL, DIM = "#ff7a6b", "#8b95a1"
CORAL_ON_LIGHT = "#c0392b"
GAP = 2
"""Columns between pages."""
MOST = 3
"""Pages side by side."""
LOWEST = 8
"""Rows of picture. Below this a page is a smudge, so fewer pages are shown, or none."""
KEPT = 8
"""Drawn pages remembered."""
LARGEST = (600, 600)
"""Pixels of a remembered page. No terminal shows more."""
USUAL_SHAPE = 0.7
"""Width over height, until the page is drawn."""
INK = 2
"""How much further from the paper every pixel is pushed, or shrunk handwriting fades away."""


class PagesView(Widget):
    def __init__(self, draw: DrawPage, *, id: str | None = None) -> None:
        super().__init__(id=id)
        self._draw = draw
        self._pages: tuple[int, ...] = ()
        self._flagged: frozenset[int] = frozenset()
        self._pictures: OrderedDict[int, Image.Image | None] = OrderedDict()  # None: could not be drawn
        self._drawing = False
        self._strips: list[Strip] | None = None

    def show(self, pages: Sequence[int], flagged: Collection[int]) -> None:
        """Up to three pages side by side. The flagged ones get a red frame."""
        self._pages, self._flagged = tuple(pages), frozenset(flagged)
        for page in self._pages:
            if page in self._pictures:
                self._pictures.move_to_end(page)
        self._changed()

    def on_resize(self) -> None:
        self._changed()

    def notify_style_update(self) -> None:
        super().notify_style_update()
        self._strips = None  # A light theme has its own coral.

    def render_line(self, y: int) -> Strip:
        if self._strips is None:
            self._strips = self._lines()
        if y < len(self._strips):
            return self._strips[y].apply_style(self.rich_style)
        return Strip.blank(self.size.width, self.rich_style)

    def _changed(self) -> None:
        # The pages shown before stay until all new ones are drawn, so no frame changes its shape on screen.
        if self._strips is None or all(page in self._pictures for page in self._fit()[0]):
            self._strips = None
            self.refresh()
        self._load()

    def _load(self) -> None:
        """One page at a time, always one that is wanted now, so pages passed by are never drawn."""
        shown, rows = self._fit()
        page = next((page for page in shown if page not in self._pictures), None)
        if rows and page is not None and not self._drawing:
            self._drawing = True
            self.run_worker(partial(self._fetch, page), thread=True)

    def _fetch(self, page: int) -> None:
        try:
            picture = self._draw(page).convert("RGB")
            picture.thumbnail(LARGEST, Image.Resampling.BOX)
        except Exception:  # Whatever is wrong with one page must not stop the screens.
            picture = None
        if not get_current_worker().is_cancelled:
            self.app.call_from_thread(self._keep, page, picture)

    def _keep(self, page: int, picture: Image.Image | None) -> None:
        self._drawing = False
        self._pictures[page] = picture
        while len(self._pictures) > KEPT:
            self._pictures.popitem(last=False)
        self._changed()

    def _shape(self, page: int) -> float:
        picture = self._pictures.get(page)
        return picture.width / picture.height if picture else USUAL_SHAPE

    def _fit(self) -> tuple[list[int], int]:
        """The pages there is room for, flagged ones first to get it, and the rows each picture gets."""
        first = sorted(self._pages, key=lambda page: page not in self._flagged)
        for count in range(min(MOST, len(first)), 0, -1):
            shown = sorted(first[:count], key=self._pages.index)
            wide = self.size.width - 2 * count - GAP * (count - 1)  # Less the frames and gaps.
            rows = min(self.size.height - 3, int(wide / (2 * sum(map(self._shape, shown)))))
            if rows >= LOWEST:
                return shown, rows
        return [], 0

    def _frame(self, page: int) -> Style:
        if page not in self._flagged:
            return Style(color=DIM)
        return Style(color=CORAL if self.app.current_theme.dark else CORAL_ON_LIGHT)

    def _label(self, page: int, room: int) -> Segment:
        """In the normal text colour. A flagged page says so too, so colour is never the only difference."""
        if page not in self._flagged:
            return Segment(f"page {page}")
        words = f"page {page}  look here"
        return Segment(words if len(words) <= room else f"page {page} ▲", self._frame(page))

    def _lines(self) -> list[Strip]:
        shown, rows = self._fit()
        gap = Segment(" " * GAP)
        if not rows:
            labels = [part for page in self._pages for part in (gap, self._label(page, self.size.width))]
            return [Strip(labels[1:]).crop(0, self.size.width)]
        boxes = [self._box(page, rows) for page in shown]
        return [Strip([part for box in boxes for part in (*box[y], gap)][:-1]) for y in range(rows + 3)]

    def _box(self, page: int, rows: int) -> list[list[Segment]]:
        """The label, and below it the framed page, as one list of segments per line."""
        style = self._frame(page)
        width = max(int(2 * rows * self._shape(page)), len(f"page {page} ▲") - 2)
        if page not in self._pictures:
            inside = _written("drawing", width, rows)
        elif (picture := self._pictures[page]) is None:
            inside = _written(f"page {page} could not be drawn", width, rows)
        else:
            inside = _half_blocks(picture, width, rows)
        label = self._label(page, width + 2)
        side = Segment("│", style)
        return [
            [label, Segment(" " * (width + 2 - len(label.text)))],
            [Segment(f"┌{'─' * width}┐", style)],
            *([side, *line, side] for line in inside),
            [Segment(f"└{'─' * width}┘", style)],
        ]


def _written(words: str, width: int, rows: int) -> list[list[Segment]]:
    lines = textwrap.wrap(words, width)
    lines = [""] * ((rows - len(lines)) // 2) + lines
    lines += [""] * (rows - len(lines))
    return [[Segment(line.center(width))] for line in lines[:rows]]


def _half_blocks(picture: Image.Image, width: int, rows: int) -> list[list[Segment]]:
    """Two square pixels in each cell: the upper one is the character, the lower one its background."""
    small = picture.resize((width, 2 * rows), Image.Resampling.BOX)
    greys = small.convert("L").histogram()
    paper, seen = 0, greys[0]
    while seen < 0.7 * width * 2 * rows:  # The grey that 7 pixels in 10 are not lighter than.
        paper += 1
        seen += greys[paper]
    small = small.point([max(0, min(255, paper - (paper - value) * INK)) for value in range(256)] * 3)
    data = small.tobytes()
    colours = [f"#{data[at : at + 3].hex()}" for at in range(0, len(data), 3)]
    return [
        [Segment("▀", Style(color=colours[top + x], bgcolor=colours[top + width + x])) for x in range(width)]
        for top in range(0, len(colours), 2 * width)
    ]
