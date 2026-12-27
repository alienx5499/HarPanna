"""`check-book` at a terminal: the real check behind the real screens. Only the model is a stand-in."""

import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partialmethod
from io import TextIOBase
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest
from textual.app import App
from textual.pilot import Pilot

import pagereader
from pagereader.adapters.terminal.app import BookApp
from pagereader.cli import main, new_book
from pagereader.domain.answers import Question
from pagereader.domain.errors import CannotContinue
from tests.adapters.terminal.on_screen import Act, text, until
from tests.small_books import model, scan_of
from tests.stand_ins import StandIn


@pytest.fixture(autouse=True)
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    return tmp_path


def at_a_terminal(monkeypatch: pytest.MonkeyPatch, act: Act) -> None:
    """Runs the screens without a window, and lets `act` use them."""
    monkeypatch.setenv("PAGEREADER_NO_SPLASH", "1")
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setattr(new_book, "_has_screens", lambda: True)
    monkeypatch.setattr(new_book, "ask", lambda _: b"")
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(fileno=lambda: 0))
    run = partialmethod(App.run, headless=True, size=(110, 32), auto_pilot=act)
    monkeypatch.setattr(BookApp, "run", run)


def test_a_terminal_shows_the_result_until_the_person_quits_and_then_keeps_the_lines(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def act(pilot: Pilot[object]) -> None:
        await until(pilot, "1 Result")
        await until(pilot, "page 3   look here")
        assert "The printed numbers jump from 4 to" in text(pilot.app)
        await pilot.press("q")

    file = scan_of(folder / "accounts.pdf", 1, 1, 1, 1)
    model(monkeypatch, file, [3, 4, 6, 7])
    at_a_terminal(monkeypatch, act)
    assert main(["check-book", str(file)]) == 0
    line, screen = capsys.readouterr().out.splitlines()
    assert line.startswith("Hold this book. Page 3: a page is missing here.")
    assert "Hold this book. Check page 3." in Path(screen).read_text()


def test_who_quits_while_the_book_is_read_can_go_on_later(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def act(pilot: Pilot[object]) -> None:
        while len(first.asked) < 2:
            await pilot.pause(0.01)
        await pilot.press("q")
        await until(pilot, "Stopping after this answer")
        may_answer.set()

    file, may_answer = scan_of(folder / "accounts.pdf", 1, 1, 1), Event()
    closed: list[bool] = []
    first = model(monkeypatch, file, [3, 4, 5])
    says = first.says

    def slowly(picture: str, question: Question) -> str:
        if len(first.asked) == 2:
            may_answer.wait(10)
        return says(picture, question)

    @contextmanager
    def opened(*_: object) -> Iterator[StandIn]:
        try:
            yield first
        finally:
            closed.append(True)

    first.says = slowly
    at_a_terminal(monkeypatch, act)
    monkeypatch.setattr("pagereader.cli.answering.open_model", opened)
    assert main(["check-book", str(file)]) == 1
    assert closed == [True]
    stopped = capsys.readouterr()
    assert stopped.out == ""
    assert stopped.err == "error: Stopped. Run the same command again to go on from here.\n"

    monkeypatch.setattr(new_book, "_has_screens", lambda: False)
    second = model(monkeypatch, file, [3, 4, 5])
    assert main(["check-book", str(file)]) == 0
    assert (len(first.asked), len(second.asked)) == (2, 4)


def test_an_error_leaves_the_screens_and_stands_below_what_the_model_said(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    @contextmanager
    def broken(*given: object) -> Iterator[StandIn]:
        messages = given[-1]
        assert isinstance(messages, TextIOBase)
        messages.write("no memory left\n")
        raise CannotContinue("The model stopped.")
        yield

    async def act(_: Pilot[object]) -> None:
        pass

    file = scan_of(folder / "accounts.pdf", 1)
    at_a_terminal(monkeypatch, act)
    monkeypatch.setattr("pagereader.cli.answering.open_model", broken)
    assert main(["check-book", str(file)]) == 1
    output = capsys.readouterr()
    assert (output.out, output.err) == ("", "no memory left\nerror: The model stopped.\n")


def test_nobody_waits_for_the_screens_when_the_output_is_not_a_terminal(folder: Path) -> None:
    code = """
import sys
from pagereader.cli import main
assert main(["check-book", "backs.pdf"]) == 1
print(*sorted({"rich", "textual"} & set(sys.modules)))
"""
    scan_of(folder / "backs.pdf", 0)
    here = os.environ | {"PYTHONPATH": str(Path(pagereader.__file__).parents[1])}
    ended = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True, env=here)
    assert "There is nothing on any page of backs." in ended.stderr
    assert ended.stdout == "\n"
