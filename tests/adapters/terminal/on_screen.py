"""What the tests of the screens share: books that are checked already, and a terminal that is not there."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import cast

from PIL import Image
from textual.app import App
from textual.pilot import Pilot
from textual.widgets import Static

from pagereader.adapters.terminal.app import BookApp, Job
from pagereader.adapters.terminal.pages_view import DrawPage
from pagereader.adapters.terminal.watching import CheckedBook
from pagereader.domain.books import CheckedScan, Finding, Reading, Scan, Sheet

type Act = Callable[[Pilot[object]], Awaitable[None]]


class PagesView(Static):
    """Stands in for the pictures of the pages, also in the style sheets. It says which ones it would show."""

    def __init__(self, _draw: DrawPage) -> None:
        super().__init__()

    def show(self, pages: Sequence[int], flagged: Sequence[int]) -> None:
        self.update(f"pictures {list(pages)} flagged {[page for page in pages if page in flagged]}")


def scan_of(count: int) -> Scan:
    return Scan("accounts", "accounts", tuple(Sheet("accounts", page) for page in range(1, count + 1)))


def readings_of(count: int) -> list[Reading]:
    """Good pages. The number printed on each is 100 more than its place."""
    return [Reading(place, place + 100, readable=True, strangeness=1.0) for place in range(1, count + 1)]


def book_of(readings: Sequence[Reading], *findings: Finding, notes: tuple[str, ...] = ()) -> CheckedBook:
    said = "Hold this book." if findings else "This book can go to a marker."
    checked = CheckedScan(scan_of(len(readings)), tuple(readings), findings)
    return CheckedBook(checked, (said, *notes), notes, Path("local/accounts.html"))


def app_of(count: int, job: Job, name: str = "accounts.pdf") -> BookApp:
    return BookApp(name, scan_of(count), job, lambda _: Image.new("RGB", (7, 10)), light=False)


def play(app: BookApp, act: Act, size: tuple[int, int] = (80, 24)) -> CheckedBook | BaseException | None:
    """What the app ends with after `act`."""

    async def run() -> None:
        async with app.run_test(size=size) as pilot:
            await act(cast(Pilot[object], pilot))

    asyncio.run(run())
    return app.return_value


def look(book: CheckedBook, act: Act, size: tuple[int, int] = (80, 24)) -> CheckedBook | BaseException | None:
    """Plays `act` when the result of a book is on the screen."""

    async def then(pilot: Pilot[object]) -> None:
        await until(pilot, "1 Result")
        await act(pilot)

    return play(app_of(len(book.checked.readings), lambda _: book), then, size)


def text(app: App[object]) -> str:
    """Every letter that is on the screen now."""
    return "\n".join(
        "".join(part.text for part in line).rstrip() for line in app.screen._compositor.render_strips()
    )


async def until(pilot: Pilot[object], words: str) -> None:
    for _ in range(300):
        await pilot.pause(0.01)
        if words in text(pilot.app):
            return
    raise AssertionError(f"{words!r} never came:\n{text(pilot.app)}")


async def press(pilot: Pilot[object], *keys: str) -> str:
    """What the screen shows after these keys."""
    await pilot.press(*keys)
    await pilot.pause()
    return text(pilot.app)
