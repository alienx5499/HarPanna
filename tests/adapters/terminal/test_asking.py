import os
import pty
import termios
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from threading import Thread

import pytest

from pagereader.adapters.terminal import asking
from pagereader.adapters.terminal.asking import ASK, Way, ask, background, way


@pytest.mark.parametrize(
    ("answer", "colour"),
    [
        (b"\x1b]11;rgb:ffff/ffff/ffff\x07\x1b[?62;c", "#ffffff"),
        (b"\x1b]11;rgb:fd/f6/e3\x1b\\\x1b[?1;2c", "#fdf6e3"),
        (b"\x1b]11;rgb:0101/0c0c/1818\x07\x1b[?62;c", "#010c18"),
        (b"\x1b]11;rgb:0/0/f\x07", "#0000ff"),
        (b"\x1b[?62;c", None),
        (b"", None),
    ],
)
def test_the_background_is_what_the_terminal_says(answer: bytes, colour: str | None) -> None:
    assert background(answer) == colour


@pytest.mark.parametrize(
    ("name", "takes"),
    [
        ("iTerm2 3.7.10", Way.CELLS),
        ("iTerm2 3.4.19", None),
        ("kitty(0.50.0)", Way.CELLS),
        ("kitty(0.27.1)", None),
        ("ghostty 1.3.1", Way.CELLS),
        ("WezTerm 20240203-110809-5046fc22", Way.PIECES),
        ("tmux 3.5a", None),
        ("XTerm(390)", None),
        ("not kitty(0.50.0)", None),
    ],
)
def test_pictures_only_for_a_terminal_that_says_it_is_one_that_can(name: str, takes: Way | None) -> None:
    assert way(b"\x1bP>|" + name.encode() + b"\x1b\\\x1b[?62;4c") is takes


def test_no_pictures_for_a_terminal_without_a_name() -> None:
    assert way(b"\x1b]11;rgb:ffff/ffff/ffff\x07\x1b[?62;4c") is None


@contextmanager
def terminal(says: bytes) -> Iterator[int]:
    """The end of a terminal that a program has. A thread at the other end says something when it is asked."""
    window, program = pty.openpty()

    def answer() -> None:
        with suppress(OSError):  # the program has closed its end
            while asked := os.read(window, 1024):
                if ASK in asked:
                    os.write(window, says)

    thread = Thread(target=answer)
    thread.start()
    try:
        yield program
    finally:
        os.close(program)
        thread.join()
        os.close(window)


def test_the_answer_is_read_and_the_terminal_is_left_as_it_was() -> None:
    said = b"\x1b]11;rgb:ffff/ffff/ffff\x07\x1b[?62;c"
    with terminal(said) as program:
        before = termios.tcgetattr(program)
        assert ask(program, program) == said
        assert termios.tcgetattr(program) == before


def test_the_keys_may_come_from_where_nothing_can_be_written() -> None:
    said = b"\x1b[?62;c"
    with terminal(said) as program:
        keys = os.open(os.ttyname(program), os.O_RDONLY | os.O_NOCTTY)
        try:
            assert ask(keys, program) == said
        finally:
            os.close(keys)


def test_nobody_waits_long_for_a_terminal_that_says_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(asking, "PATIENCE", 0.01)
    with terminal(b"") as program:
        before = termios.tcgetattr(program)
        assert ask(program, program) == b""
        assert termios.tcgetattr(program) == before
