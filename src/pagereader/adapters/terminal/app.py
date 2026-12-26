"""The terminal screens for one new book. The check runs beside them, in a thread."""

import asyncio
import os
from collections.abc import Callable, Collection
from signal import SIGINT, SIGTERM
from typing import ClassVar, cast

from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.message import Message
from textual.screen import Screen
from textual.widgets import ContentSwitcher, Static
from textual.worker import Worker, get_current_worker

from ...domain.books import Scan
from .album import Album, DrawPage
from .asking import background, way
from .bars import TABS, Keys, TabLine, TopBar
from .driver import PictureDriver, cell
from .every_page import EveryPage
from .look import theme
from .pages_view import PagesView
from .pictures import Pictures
from .reading import Reading
from .result import OpenPage, Result
from .splash import Splash, wanted
from .watching import CheckedBook, Progress, Watcher, not_seen
from .what_was_read import WhatWasRead

type Job = Callable[[Watcher], CheckedBook]
"""The whole check of the book."""

KEYS = (("?", "help"), ("Tab", "next tab"), ("↑↓", "select"), ("o", "browser"), ("q", "quit"))
LARGE = ("Enter", "large")
HELP = (
    ("1 2 3", "go to this tab, Tab goes to the next one"),
    ("↑ ↓ ← →", "select, also with j and k or the mouse"),
    ("Enter", "see the page as large as the window"),
    ("o", "open the result in the browser"),
    ("Esc", "go back"),
    ("q", "quit, the result stays in the terminal"),
)
SHEET = (
    ("13", "in the corner: the number printed on the page"),
    ("14", "on the line: which page of the file it is"),
    (("█ █", "$error"), "red pegs: look at this page"),
)


class Help(Screen[None]):
    BINDINGS: ClassVar[list[BindingType]] = [Binding("question_mark,escape", "dismiss", show=False)]

    def compose(self) -> ComposeResult:
        yield cast("BookApp", self.app).top_bar()
        with Vertical(classes="body"):
            for rows in (HELP, SHEET):
                keys = Content("\n").join(Content.assemble(key) for key, _ in rows)
                yield Horizontal(
                    Static(keys, classes="key"), Static("\n".join(told for _, told in rows)), classes="part"
                )
        yield Keys(("Esc", "back"), ("q", "quit"))


class OnePage(Screen[None]):
    """One page, as large as the window."""

    BINDINGS: ClassVar[list[BindingType]] = [Binding("enter,escape", "dismiss", show=False)]

    def __init__(self, page: int, look: Collection[int]) -> None:
        super().__init__()
        self._page, self._look = page, look

    def compose(self) -> ComposeResult:
        app = cast("BookApp", self.app)
        yield app.top_bar()
        view = PagesView(app.album)
        view.show([self._page], self._look)
        yield view
        yield Keys(("Esc", "back"), ("q", "quit"))


class BookScreen(Screen[None]):
    """The name of the book on top, then how far the reading is or the tabs with the result, then the keys."""

    HORIZONTAL_BREAKPOINTS = [(0, "-narrow"), (60, "-wide"), (100, "-broad")]  # noqa: RUF012 - from textual
    VERTICAL_BREAKPOINTS = [(0, "-flat"), (15, "-low"), (24, "-middle"), (28, "-high")]  # noqa: RUF012
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("tab", "turn(1)", show=False),
        Binding("shift+tab", "turn(-1)", show=False),
        *(Binding(str(tab + 1), f"open({tab})", show=False) for tab in range(len(TABS))),
        Binding("escape", "open(0)", show=False),
        Binding("question_mark", "app.push_screen('help')", show=False),
        Binding("o", "browser", show=False),
    ]

    def __init__(self, progress: Progress, album: Album) -> None:
        super().__init__()
        self._album = album
        self._tabs = TabLine()
        self._tabs.display = False
        self._reading = Reading(progress, album)
        self._keys = Keys(("q", "stop"))
        self._book: CheckedBook | None = None

    def compose(self) -> ComposeResult:
        yield Static("Make this window larger\nIt needs 60 letters across and 15 lines", id="too-small")
        with Vertical(id="all"):
            yield cast("BookApp", self.app).top_bar(self._tabs)
            with Vertical(classes="body"):
                yield self._reading
            yield self._keys

    def show(self, progress: Progress) -> None:
        self._reading.show(progress)

    def stopping(self) -> None:
        self._reading.stopping()
        self._keys.show(())

    async def show_result(self, book: CheckedBook) -> None:
        self._book = book
        tabs = (Result(book, self._album), EveryPage(book, self._album), WhatWasRead(book, self._album))
        for index, tab in enumerate(tabs):
            tab.id = f"tab-{index}"
        await self._reading.remove()
        await self.query_one(".body").mount(ContentSwitcher(*tabs, initial="tab-0"))
        self._tabs.display = True
        self._keys.show([*KEYS[:3], *[LARGE] * self._album.sharp, *KEYS[3:]])
        self.action_open(0)

    def action_open(self, tab: int) -> None:
        if self._book:
            self._tabs.current = tab
            tabs = self.query_one(ContentSwitcher)
            tabs.current = f"tab-{tab}"
            self.set_focus(next((each for each in tabs.children[tab].query("*") if each.focusable), None))

    def action_turn(self, step: int) -> None:
        self.action_open((self._tabs.current + step) % len(TABS))

    def on_tab_line_picked(self, picked: TabLine.Picked) -> None:
        self.action_open(picked.index)

    def on_open_page(self, message: OpenPage) -> None:
        if self._book and self._album.sharp:
            self.app.push_screen(OnePage(message.page, self._book.checked.flagged))

    def action_browser(self) -> None:
        if self._book:
            self.app.open_url(self._book.page.absolute().as_uri())


class BookApp(App[CheckedBook | BaseException]):
    """Ends with the checked book, or with what stopped the check."""

    ENABLE_COMMAND_PALETTE = False
    SCREENS: ClassVar[dict[str, Callable[[], Screen[None]]]] = {"help": Help}
    BINDINGS: ClassVar[list[BindingType]] = [Binding("q,ctrl+c,ctrl+q", "leave", show=False, priority=True)]
    CSS = """
    Screen { background: ansi_default; color: ansi_default; }
    #too-small { display: none; padding: 1 2; }
    .-narrow #too-small, .-flat #too-small { display: block; }
    .-narrow #all, .-flat #all { display: none; }
    .body, OnePage PagesView { height: 1fr; margin: 1 2; }
    .-low .body { margin: 0 2; }
    .part { height: auto; margin-bottom: 1; }
    .part .key { width: 10; }
    ContentSwitcher, .split, .split > * { width: 1fr; height: 1fr; }
    PagesView { width: 1fr; }
    Result PagesView, WhatWasRead PagesView { height: 1fr; }
    #count { margin-bottom: 1; }
    .-high #count { margin: 1 0; }
    .-broad .split { layout: horizontal; }
    .-broad .left { margin-right: 4; }
    .-broad Result .left { width: 38; }
    .-broad EveryPage .left { width: 60%; }
    .-broad WhatWasRead .left { width: 72; }
    .-low BookLine, .-middle BookLine, .-low PagesView { display: none; }
    .-low .right, .-middle .right { height: auto; }
    .-middle EveryPage PagesView { display: none; }
    .-middle.-broad EveryPage PagesView { display: block; }
    .-middle.-broad .right { height: 1fr; }
    App:nocolor PagesView { display: none; }
    """

    class Told(Message):
        def __init__(self, progress: Progress) -> None:
            super().__init__()
            self.progress = progress

    class Ended(Message):
        def __init__(self, outcome: CheckedBook | BaseException) -> None:
            super().__init__()
            self.outcome = outcome

    def __init__(self, name: str, scan: Scan, job: Job, draw: DrawPage, *, answer: bytes = b"") -> None:
        """`answer` is what the terminal said when it was asked."""
        takes = way(answer)
        super().__init__(ansi_color=True, driver_class=PictureDriver if takes else None)
        if self.no_color or self.console.color_system != "truecolor":
            takes = None  # the colour of the letters is the number of the picture
        self.pictures = Pictures(takes, self._send, cell)
        self.album = Album(len(scan.sheets), draw, self.pictures)
        self.register_theme(theme(background(answer)))
        self.theme = "paper"
        # A file name can hold anything, also what moves the cursor.
        self._file = "".join(
            letter if letter.isprintable() else "\N{REPLACEMENT CHARACTER}" for letter in name
        )
        self._scan, self._job = scan, job
        self._book = BookScreen(Progress("Drawing the pages", not_seen(scan)), self.album)
        self._checking: Worker[None] | None = None
        self._result: CheckedBook | None = None

    def get_default_screen(self) -> Screen[None]:
        return self._book

    def _send(self, data: str) -> None:
        if self._driver:
            self._driver.write(data)

    def top_bar(self, tabs: TabLine | None = None) -> TopBar:
        return TopBar(self._file, len(self._scan.sheets), tabs)

    def on_unmount(self) -> None:
        self.album.close()

    def on_mount(self) -> None:
        for signal in (SIGINT, SIGTERM):
            asyncio.get_running_loop().add_signal_handler(signal, self.action_leave)
        self._checking = self.run_worker(self._check, thread=True)
        if wanted(*self.size, os.environ):
            self.push_screen(Splash(self._file))

    def _check(self) -> None:
        worker = get_current_worker()
        outcome: CheckedBook | BaseException
        try:
            outcome = self._job(
                Watcher(
                    self._scan, lambda told: self.post_message(self.Told(told)), lambda: worker.is_cancelled
                )
            )
        except BaseException as error:  # whatever it is, it is raised again when the terminal is restored
            outcome = error
        self.post_message(self.Ended(outcome))

    def on_book_app_told(self, message: Told) -> None:
        if self._checking and not self._checking.is_cancelled:
            self._book.show(message.progress)

    async def on_book_app_ended(self, message: Ended) -> None:
        if isinstance(message.outcome, BaseException) or (self._checking and self._checking.is_cancelled):
            self.exit(message.outcome)
        else:
            self._result = message.outcome
            await self._book.show_result(message.outcome)

    def action_leave(self) -> None:
        """With the result this is the end. Before it, the check first stops, after the current answer."""
        if self._result:
            self.exit(self._result)
        elif self._checking:
            self._checking.cancel()
            self._book.stopping()
