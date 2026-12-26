"""Between the check of a book, which runs in a thread of its own, and the screens that show how far it is."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from time import monotonic

from ...application.book_check import Asked, Seen, seen_so_far
from ...domain.books import CheckedScan, Scan
from ...domain.pages import Pin
from ..answers import Recorded

STEADY = 4
"""Answers until the time that is left can be told. The first ones say little."""


@dataclass(frozen=True)
class CheckedBook:
    """What a check ends with."""

    checked: CheckedScan
    said: tuple[str, ...]
    """For the clerk: the verdict, then the findings and the notes."""
    notes: tuple[str, ...]
    page: Path
    """The HTML page."""


@dataclass(frozen=True)
class Progress:
    doing: str
    pages: Sequence[Seen]
    done: int = 0
    of: int = 0
    pace: tuple[str, ...] = ()
    """The time that is left and the pages a minute, as soon as they are known."""


class Watcher:
    """Tells the screens about every answer, and stops the check when the person has left."""

    def __init__(self, scan: Scan, tell: Callable[[Progress], object], has_left: Callable[[], bool]) -> None:
        self._scan, self._tell, self._has_left = scan, tell, has_left
        self._loaded = False
        self._verb = "Reading"
        self._tell(Progress("Drawing the pages", not_seen(scan)))

    def go_on(self) -> None:
        """Ends the check like Ctrl-C does without screens: what is answered already stays recorded."""
        if self._has_left():
            raise KeyboardInterrupt

    def follow(
        self, pins: Mapping[str, Pin], reader: Recorded, missing: Asked
    ) -> Callable[[int, float], None]:
        """Shows what is recorded already, and gives what `ask_all` tells after each answer."""
        verb, self._verb = self._verb, "Looking again at"
        seen = partial(seen_so_far, self._scan, pins, reader)
        waiting = sum(page.waits for page in seen(missing))
        answered: list[float] = []

        def show() -> None:
            pages = seen(reader.missing(missing))
            now = place_now(pages)
            doing = f"{verb} page {now}" if self._loaded else "Loading the model"
            pace = _pace(answered, len(missing), waiting)
            told = Progress(doing if now else "Comparing the pages", pages, len(answered), len(missing), pace)
            self._tell(told)

        def tell(_done: int, _seconds_left: float) -> None:
            # Those seconds also count the loading of the model, so the pace here is measured without it.
            self.go_on()
            self._loaded = True
            answered.append(monotonic())
            show()

        show()
        return tell


def not_seen(scan: Scan) -> list[Seen]:
    return [Seen(place, None, waits=True) for place in range(1, len(scan.sheets) + 1)]


def place_now(pages: Sequence[Seen]) -> int | None:
    """The page that is being read: the first one that waits."""
    return next((page.place for page in pages if page.waits), None)


def _pace(answered: Sequence[float], of: int, pages: int) -> tuple[str, ...]:
    if not STEADY <= len(answered) < of:
        return ()
    each = max((answered[-1] - answered[0]) / (len(answered) - 1), 0.001)
    return _about(each * (of - len(answered))), f"{60 / each * pages / of:.0f} pages a minute"


def _about(seconds: float) -> str:
    tens = max(10, round(seconds, -1))
    return f"about {tens:.0f} s left" if tens < 100 else f"about {seconds / 60:.0f} min left"
