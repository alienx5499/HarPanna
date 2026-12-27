"""The screens around the check: how far it is, how a person stops it, and how it ends."""

import signal
from threading import Event

import pytest
from textual.app import ComposeResult
from textual.pilot import Pilot
from textual.screen import Screen
from textual.widgets import Label

from pagereader.adapters.terminal import app as screens
from pagereader.adapters.terminal.app import BookApp
from pagereader.adapters.terminal.watching import CheckedBook, Progress, Watcher
from pagereader.application.book_check import Seen
from pagereader.domain.errors import CannotContinue
from tests.adapters.terminal.on_screen import app_of, book_of, look, play, press, readings_of, text, until

BOOK = book_of(readings_of(4))
HALF = [
    Seen(1, None, waits=False),
    Seen(2, 7, waits=False),
    Seen(3, 8, waits=True),
    Seen(4, None, waits=True),
]


def test_the_reading_shows_every_page_and_how_far_it_is() -> None:
    answered = Event()

    def job(_: Watcher) -> CheckedBook:
        answered.wait(10)
        return BOOK

    async def act(pilot: Pilot[object]) -> None:
        assert "Drawing the pages" in text(pilot.app)
        assert "har panna  accounts.pdf  4 pages\n" in text(pilot.app)
        pace = ("about 2 min left", "15 pages a minute")
        pilot.app.post_message(BookApp.Told(Progress("Reading page 3", HALF, 5, 8, pace)))
        await until(pilot, "Reading page 3")
        shown = text(pilot.app)
        assert "5 of 8 answers   about 2 min left   15 pages a minute" in shown
        assert "─ 3 ─" in shown  # the page that is read now, between its pegs
        assert " 7\n" in shown
        assert "q stop" in shown
        assert "1 Result" not in shown
        answered.set()
        await until(pilot, "1 Result")
        await press(pilot, "q")

    assert play(app_of(4, job), act) is BOOK


@pytest.mark.parametrize("size", [(60, 15), (80, 24), (91, 24), (92, 24), (110, 32), (200, 60)])
def test_the_progress_is_never_cut_in_a_word(size: tuple[int, int]) -> None:
    answered = Event()

    async def act(pilot: Pilot[object]) -> None:
        pace = ("about 90 s left", "15 pages a minute")
        pilot.app.post_message(BookApp.Told(Progress("Looking again at page 30", HALF, 150, 198, pace)))
        await until(pilot, "Looking again at page 30")
        lines = text(pilot.app).splitlines()
        assert max(map(len, lines)) <= size[0]
        assert any("150 of 198 answers" in line for line in lines)
        assert ("about 90 s left" in text(pilot.app)) == (size[0] >= 80)
        assert ("15 pages a minute" in text(pilot.app)) == ("15 pages" in text(pilot.app))
        await pilot.press("q")
        answered.set()

    def job(watcher: Watcher) -> CheckedBook:
        answered.wait(10)
        watcher.go_on()
        return BOOK

    play(app_of(4, job), act, size)


@pytest.mark.parametrize("way", ["q", "ctrl+c", signal.SIGINT, signal.SIGTERM])
def test_who_leaves_while_it_reads_waits_only_for_the_current_answer(way: str | signal.Signals) -> None:
    asked, answered, answers = Event(), Event(), []

    def job(watcher: Watcher) -> CheckedBook:
        while True:
            asked.set()
            answered.wait(10)
            answers.append("Yes")
            watcher.go_on()

    async def act(pilot: Pilot[object]) -> None:
        asked.wait(10)
        if isinstance(way, signal.Signals):
            signal.raise_signal(way)
        else:
            await pilot.press(way)
        await until(pilot, "Stopping after this answer")
        assert "q stop" not in text(pilot.app)
        answered.set()
        # The thread still has to say that it ended. Leaving here would close the app before that.
        for _ in range(300):
            if pilot.app.return_value is not None:
                break
            await pilot.pause(0.01)

    assert isinstance(play(app_of(4, job), act), KeyboardInterrupt)
    assert len(answers) == 1


@pytest.mark.parametrize("error", [CannotContinue("The model is gone."), ValueError("a mistake of mine")])
def test_an_error_ends_the_screens_and_comes_out_of_them(error: Exception) -> None:
    def job(_: Watcher) -> CheckedBook:
        raise error

    async def act(_: Pilot[object]) -> None:
        pass

    assert play(app_of(4, job), act) is error


def test_a_file_name_cannot_move_the_cursor_or_set_colours() -> None:
    async def act(pilot: Pilot[object]) -> None:
        await until(pilot, "1 Result")
        assert "har panna  a[red]b\ufffd[31m\ufffdc.pdf  1 page " in text(pilot.app)

    play(app_of(1, lambda _: book_of(readings_of(1)), "a[red]b\x1b[31m\nc.pdf"), act)


def test_a_long_file_name_leaves_room_for_the_result() -> None:
    async def act(pilot: Pilot[object]) -> None:
        await until(pilot, "1 Result")
        assert "This book can go to a marker" in text(pilot.app)
        assert "q quit" in text(pilot.app)

    play(app_of(4, lambda _: BOOK, "a long name " * 20 + ".pdf"), act)


@pytest.mark.parametrize("size", [(59, 24), (80, 14)])
def test_a_small_window_says_what_it_needs_until_it_is_larger(size: tuple[int, int]) -> None:
    async def act(pilot: Pilot[object]) -> None:
        await pilot.resize_terminal(*size)
        await pilot.pause()
        assert "Make this window larger" in text(pilot.app)
        assert "accounts.pdf" not in text(pilot.app)
        await pilot.resize_terminal(60, 15)
        await pilot.pause()
        assert "Make this window larger" not in text(pilot.app)
        assert "This book can go to a marker" in text(pilot.app)
        assert "q quit" in text(pilot.app)

    look(BOOK, act)


@pytest.mark.parametrize("key", ["pagedown", "pageup"])
def test_a_page_key_in_a_window_that_is_too_small_does_not_end_the_screens(key: str) -> None:
    async def act(pilot: Pilot[object]) -> None:
        await pilot.resize_terminal(59, 14)
        await press(pilot, "3", key, "1", key, "q")

    assert look(BOOK, act) is BOOK


class Opening(Screen[None]):
    def __init__(self, caption: str) -> None:
        super().__init__()
        self._caption = caption

    def compose(self) -> ComposeResult:
        yield Label(f"opening {self._caption}")

    def on_key(self) -> None:
        self.dismiss()


def test_the_result_is_there_when_the_opening_is_over(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(screens, "wanted", lambda *_: True)
    monkeypatch.setattr(screens, "Splash", Opening)

    async def act(pilot: Pilot[object]) -> None:
        await until(pilot, "opening accounts.pdf")
        await press(pilot, "space")
        await until(pilot, "This book can go to a marker")

    play(app_of(4, lambda _: BOOK), act)


def test_no_opening_where_it_is_not_wanted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(screens, "Splash", Opening)

    async def act(pilot: Pilot[object]) -> None:
        assert not isinstance(pilot.app.screen, Opening)

    look(BOOK, act)


def test_without_colours_every_letter_keeps_the_colour_of_the_terminal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NO_COLOR", "1")

    async def act(pilot: Pilot[object]) -> None:
        lines = pilot.app.screen._compositor.render_strips()
        assert all(
            color is None or color.is_default
            for line in lines
            for part in line
            if part.style
            for color in (part.style.color, part.style.bgcolor)
        )

    look(BOOK, act)
