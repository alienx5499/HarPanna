import os
import pty
import termios
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from threading import Thread

import pytest

from pagereader.adapters.terminal import background
from pagereader.adapters.terminal.background import ASK, ask_background, is_light


@pytest.mark.parametrize(
    ("answer", "light"),
    [
        (b"\x1b]11;rgb:ffff/ffff/ffff\x07\x1b[?62;c", True),
        (b"\x1b]11;rgb:fd/f6/e3\x1b\\\x1b[?1;2c", True),
        (b"\x1b]11;rgb:0101/0c0c/1818\x07\x1b[?62;c", False),
        (b"\x1b]11;rgb:0/0/f\x07", False),
        (b"\x1b[?62;c", False),
        (b"", False),
    ],
)
def test_dark_letters_only_on_a_background_that_is_known_to_be_light(answer: bytes, light: bool) -> None:
    assert is_light(answer) is light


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
        assert ask_background(program) == said
        assert termios.tcgetattr(program) == before


def test_nobody_waits_long_for_a_terminal_that_says_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(background, "PATIENCE", 0.01)
    with terminal(b"") as program:
        before = termios.tcgetattr(program)
        assert ask_background(program) == b""
        assert termios.tcgetattr(program) == before
