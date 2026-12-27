"""The pictures of the pages, made one at a time in a thread of their own and kept while they are needed."""

import asyncio
from collections import OrderedDict
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from math import isqrt

from PIL import Image

from .paper import ink, ruled, written
from .pictures import Drawn, Pictures

type DrawPage = Callable[[int], Image.Image]
"""Gives the picture of the page with this number in the scan, counted from 1."""

KEPT = 8
"""Large pictures remembered. No screen shows as many at once."""
SMALL = 14_000_000
"""Points of all small pictures of a book together."""
NARROWEST = 6
"""Columns of a sheet, for two pegs and a number between them."""
USUAL_SHAPE = 0.7
"""Width over height of a page that cannot be drawn."""


class Album:
    def __init__(self, count: int, draw: DrawPage, pictures: Pictures) -> None:
        self._draw, self._pictures = draw, pictures
        side = min(1200, isqrt(SMALL // count))
        self._most = side, side
        self._pages: OrderedDict[int, Image.Image | None] = OrderedDict()  # None: could not be drawn
        self._small: dict[int, Image.Image | None] = {}
        self._large: OrderedDict[tuple[int, int, int], Drawn] = OrderedDict()
        self._one = ThreadPoolExecutor(1, "pictures")

    @property
    def sharp(self) -> bool:
        return self._pictures.sharp

    @property
    def ratio(self) -> float:
        """The height of a cell over its width."""
        return self._pictures.ratio

    async def shape(self, page: int) -> float:
        """Width over height."""
        return await self._made(self._shape, page)

    async def large(self, page: int, columns: int, rows: int) -> Drawn:
        return await self._made(self._drawn_large, page, columns, rows)

    async def small(self, page: int, columns: int, rows: int, *, light: bool) -> Drawn:
        """In at most this many columns, for whoever asks to keep, and then to `forget`."""
        return await self._made(self._drawn_small, page, columns, rows, light=light)

    def forget(self, drawn: Iterable[Drawn]) -> None:
        for each in drawn:
            self._pictures.forget(each)

    def close(self) -> None:
        self._one.shutdown(wait=False, cancel_futures=True)

    async def _made[**P, T](self, make: Callable[P, T], *args: P.args, **named: P.kwargs) -> T:
        # One at a time and only while somebody waits, so pages passed by are never drawn.
        return await asyncio.get_running_loop().run_in_executor(self._one, partial(make, *args, **named))

    def _shape(self, page: int) -> float:
        picture = self._page(page)
        return picture.width / picture.height if picture else USUAL_SHAPE

    def _page(self, page: int) -> Image.Image | None:
        if page not in self._pages:
            try:
                picture = self._draw(page).convert("RGB")
            except Exception:  # Whatever is wrong with one page must not stop the screens.
                self._pages[page] = self._small[page] = None
            else:
                self._pages[page] = picture
                self._small[page] = small = picture.copy()
                small.thumbnail(self._most, Image.Resampling.BOX)
        self._pages.move_to_end(page)
        while len(self._pages) > KEPT:
            self._pages.popitem(last=False)
        return self._pages[page]

    def _drawn_large(self, page: int, columns: int, rows: int) -> Drawn:
        key = page, columns, rows
        if key not in self._large:
            picture = self._page(page)
            if picture is None:
                return Drawn(written(f"Page {page} could not be drawn", columns, rows))
            self._large[key] = self._pictures.draw(picture, columns, rows)
        self._large.move_to_end(key)
        while len(self._large) > KEPT:
            self._pictures.forget(self._large.popitem(last=False)[1])
        return self._large[key]

    def _drawn_small(self, page: int, columns: int, rows: int, *, light: bool) -> Drawn:
        picture = self._small[page] if page in self._small else self._page(page) and self._small[page]
        if picture is None:
            return Drawn(ruled(columns, rows, light=light))
        if (own := round(rows * self.ratio * picture.width / picture.height)) < 0.9 * columns:
            columns = max(NARROWEST, own)  # it hangs the other way than most pages
        if self.sharp:
            return self._pictures.draw(picture, columns, rows, edge=light)
        return Drawn(ruled(columns, rows, ink(picture, columns, rows), light=light))
