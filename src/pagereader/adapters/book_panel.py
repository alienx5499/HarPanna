"""The panel in the terminal while a new book is read: one box for each page, and the result at the end."""

from collections.abc import Callable, Mapping, Sequence
from datetime import timedelta
from enum import Enum
from itertools import batched
from typing import Self

from rich.console import Console, Group, RenderableType
from rich.live import Live
from rich.padding import Padding
from rich.panel import Panel
from rich.progress_bar import ProgressBar
from rich.table import Table
from rich.text import Text

from ..application.book_check import Asked, Seen, seen_so_far
from ..domain.books import CheckedScan, Finding, Scan
from ..domain.pages import Pin
from .answers import Recorded

BOX, EDGE = 4, 6
"""The width of a box, and of the frame with its inner margin on both sides."""
KEY = "Top: place in the file. Below: the printed page number, if one was seen."


class Mark(Enum):
    """What the box of a page looks like. Every one has its own paper and ink, so it reads on any theme."""

    WAITS = "#8fa0ad on #22303c"
    NOW = "bold #010c18 on #52ffd0"
    READ = "#ffffff on #35566b"
    FINE = "#ffffff on #17724a"
    LOOK = "bold #000000 on #ff7a6b"


class BookPanel:
    """Follows the reading of one book and redraws the panel after every answer."""

    def __init__(self, scan: Scan, pins: Mapping[str, Pin], console: Console) -> None:
        self._scan, self._pins = scan, pins
        self._live = Live(console=console, auto_refresh=False)
        self._verb = "Reading"

    def __enter__(self) -> Self:
        self._live.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._live.stop()

    def follow(self, reader: Recorded, missing: Asked) -> Callable[[int, float], None]:
        """Shows what is recorded already, and gives what `ask_all` tells after each answer."""
        verb, self._verb = self._verb, "Looking again at"

        def tell(done: int, seconds_left: float) -> None:
            pages = seen_so_far(self._scan, self._pins, reader, reader.missing(missing))
            now = next((page.place for page in pages if page.waits), None)
            doing = f"{verb} place {now}" if now and done else "Loading the model" if now else "Comparing"
            left = f"{timedelta(seconds=round(seconds_left))} left" if done else ""
            self._show(pages, None, [_progress(doing, done, len(missing), left)])

        tell(0, 0)
        return tell

    def finish(self, checked: CheckedScan, reader: Recorded, said: Sequence[str]) -> None:
        """The result: first the line that decides, then where to look and why."""
        verdict, *reasons = said
        style = "bold #ff7a6b" if checked.findings else "bold #2fbf7f"
        pages = seen_so_far(self._scan, self._pins, reader, [])
        self._show(pages, checked.findings, [Text(verdict, style), *map(Text, reasons)])

    def _show(
        self, pages: Sequence[Seen], findings: Sequence[Finding] | None, foot: Sequence[RenderableType]
    ) -> None:
        wide = self._live.console.width
        self._live.update(panel(self._scan.id, pages, findings, foot, wide), refresh=True)


def marks(pages: Sequence[Seen], findings: Sequence[Finding] | None) -> list[Mark]:
    """No findings yet: how far the reading is. Afterwards: which places a person should look at."""
    if findings is not None:
        flagged = {place for finding in findings for place in finding.places}
        return [Mark.LOOK if page.place in flagged else Mark.FINE for page in pages]
    now = next((page.place for page in pages if page.waits), None)
    return [Mark.NOW if page.place == now else Mark.WAITS if page.waits else Mark.READ for page in pages]


def panel(
    title: str,
    pages: Sequence[Seen],
    findings: Sequence[Finding] | None,
    foot: Sequence[RenderableType],
    wide: int,
) -> Panel:
    row = max(1, (wide - EDGE + 1) // (BOX + 1))
    marked = zip(pages, marks(pages, findings), strict=True)
    boxes = [Padding(_boxes(some), (0, 0, 1, 0)) for some in batched(marked, row, strict=False)]
    return Panel(
        Group(Text(KEY, "dim"), Text(), *boxes, *foot),
        title=Text(f"{title}, {len(pages)} pages", "bold"),
        title_align="left",
        padding=(0, 2),
        width=wide,
    )


def _boxes(some: Sequence[tuple[Seen, Mark]]) -> Text:
    """Two lines of boxes. The number waits as a dot, and a dash is a page without one."""
    top, below = Text(), Text()
    for page, mark in some:
        place = f"!{page.place}" if mark is Mark.LOOK else str(page.place)
        number = "·" if page.waits and page.number is None else str(page.number or "-")
        for line, written in ((top, place), (below, number)):
            line.append(f"{written:^{BOX}}", mark.value).append(" ")
    top.rstrip()
    below.rstrip()
    return Text("\n").join([top, below])


def _progress(doing: str, done: int, of: int, left: str) -> Table:
    line = Table.grid(expand=True, padding=(0, 2))
    line.add_column(width=24)
    line.add_column(ratio=1)
    line.add_column(no_wrap=True)
    line.add_column(no_wrap=True)
    bar = ProgressBar(total=max(of, 1), completed=done, complete_style="#52ffd0", finished_style="#52ffd0")
    line.add_row(doing, bar, f"{done} of {of} asked", left)
    return line
