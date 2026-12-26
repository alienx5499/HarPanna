"""The terminal screens for one new book. The check runs beside them, in a thread."""

import asyncio
import os
from collections.abc import Callable
from signal import SIGINT, SIGTERM
from typing import ClassVar

from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.content import Content
from textual.message import Message
from textual.reactive import reactive
from textual.screen import Screen
from textual.widgets import ContentSwitcher, Static
from textual.worker import Worker, get_current_worker

from ...domain.books import Scan
from .look import DARK, LIGHT
from .pages_view import DrawPage
from .reading import Reading
from .result import EveryPage, Result, WhatWasRead
from .splash import Splash, wanted
from .watching import CheckedBook, Progress, Watcher, not_seen

type Job = Callable[[Watcher], CheckedBook]
"""The whole check of the book."""

TABS = ("Result", "Pages", "What was read")
KEYS = "? help   Tab next tab   ↑↓ select   o browser   q quit"
HELP = (
    ("1 2 3", "go to this tab, Tab goes to the next one"),
    ("↑ ↓ ← →", "select, also with j and k or the mouse"),
    ("o", "open the result in the browser"),
    ("Esc", "go back"),
    ("q", "quit, the result stays in the terminal"),
)
SHEET = (
    ("13", "top right: the number printed on the page"),
    ("14", "at the bottom: which page of the file it is"),
    ("!", "look at this page"),
)


class TabLine(Static):
    """The names of the tabs. The open one stands out."""

    current: reactive[int] = reactive(0)

    class Picked(Message):
        def __init__(self, index: int) -> None:
            super().__init__()
            self.index = index

    def render(self) -> Content:
        names = [
            Content.styled(f"{number} {name}", "reverse $primary" if number == self.current + 1 else "")
            for number, name in enumerate(TABS, start=1)
        ]
        return Content("   ").join(names)

    def on_click(self, event: events.Click) -> None:
        at, end = event.get_content_offset(self), 0
        for index, name in enumerate(TABS):
            start, end = end, end + len(f"1 {name}")
            if at and start <= at.x < end:
                self.post_message(self.Picked(index))
            end += 3


class Help(Screen[None]):
    BINDINGS: ClassVar[list[BindingType]] = [Binding("question_mark,escape", "dismiss", show=False)]

    def compose(self) -> ComposeResult:
        for rows in (HELP, SHEET):
            yield Static("\n".join(f"{key:<10}{told}" for key, told in rows), classes="part")
        yield Static("Esc back   q quit", classes="keys")


class BookScreen(Screen[None]):
    """The name of the book on top, then how far the reading is or the tabs with the result, then the keys."""

    HORIZONTAL_BREAKPOINTS = [(0, "-narrow"), (60, "-wide")]  # noqa: RUF012 - declared by textual
    VERTICAL_BREAKPOINTS = [(0, "-flat"), (15, "-low"), (24, "-middle"), (28, "-high")]  # noqa: RUF012
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("tab", "turn(1)", show=False),
        Binding("shift+tab", "turn(-1)", show=False),
        *(Binding(str(tab + 1), f"open({tab})", show=False) for tab in range(len(TABS))),
        Binding("escape", "open(0)", show=False),
        Binding("question_mark", "app.push_screen('help')", show=False),
        Binding("o", "browser", show=False),
    ]

    def __init__(self, name: str, progress: Progress) -> None:
        super().__init__()
        count = len(progress.pages)
        pages = f"   {count} page{'s' * (count > 1)}"
        self._title = Content.assemble("har panna: ", name, (pages, "$secondary"))
        self._tabs = TabLine()
        self._tabs.display = False
        self._reading = Reading(progress)
        self._keys = Static("q stop", classes="keys")
        self._book: CheckedBook | None = None

    def compose(self) -> ComposeResult:
        yield Static("Make this window larger\nIt needs 60 letters across and 15 lines", id="too-small")
        with Vertical(id="all"):
            yield Static(self._title, id="title")
            yield self._tabs
            yield self._reading
            yield self._keys

    def show(self, progress: Progress) -> None:
        self._reading.show(progress)

    def stopping(self) -> None:
        self._reading.stopping()
        self._keys.update("")

    async def show_result(self, book: CheckedBook, draw: DrawPage) -> None:
        self._book = book
        tabs = (Result(book, draw), EveryPage(book, draw), WhatWasRead(book))
        for index, tab in enumerate(tabs):
            tab.id = f"tab-{index}"
        await self._reading.remove()
        await self.query_one("#all").mount(ContentSwitcher(*tabs, initial="tab-0"), after=self._tabs)
        self._tabs.display = True
        self._keys.update(KEYS)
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
    #title, TabLine, .part { padding: 0 2; }
    .-high #title, .part, Reading, ContentSwitcher { margin-top: 1; }
    .keys { height: 1; padding: 0 2; margin-top: 1; color: $secondary; }
    ContentSwitcher, Reading { height: 1fr; }
    .-high #reason { margin-bottom: 1; }
    .-low PagesView, .-middle EveryPage PagesView { display: none; }
    .-low Result Choice { max-height: 50%; }
    .-middle EveryPage VerticalScroll { height: 1fr; }
    .-middle EveryPage Horizontal { height: 8; }
    App:nocolor PagesView { display: none; }
    .-low #about, .-middle #about { width: 1fr; }
    """

    class Told(Message):
        def __init__(self, progress: Progress) -> None:
            super().__init__()
            self.progress = progress

    class Ended(Message):
        def __init__(self, outcome: CheckedBook | BaseException) -> None:
            super().__init__()
            self.outcome = outcome

    def __init__(self, name: str, scan: Scan, job: Job, draw: DrawPage, *, light: bool) -> None:
        super().__init__(ansi_color=True)
        for theme in (DARK, LIGHT):
            self.register_theme(theme)
        self.theme = (LIGHT if light else DARK).name
        # A file name can hold anything, also what moves the cursor.
        self._file = "".join(
            letter if letter.isprintable() else "\N{REPLACEMENT CHARACTER}" for letter in name
        )
        self._scan, self._job, self._draw = scan, job, draw
        self._book = BookScreen(self._file, Progress("Drawing the pages", not_seen(scan)))
        self._checking: Worker[None] | None = None
        self._result: CheckedBook | None = None

    def get_default_screen(self) -> Screen[None]:
        return self._book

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
            await self._book.show_result(message.outcome, self._draw)

    def action_leave(self) -> None:
        """With the result this is the end. Before it, the check first stops, after the current answer."""
        if self._result:
            self.exit(self._result)
        elif self._checking:
            self._checking.cancel()
            self._book.stopping()
