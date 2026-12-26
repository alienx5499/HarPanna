"""The screens in a real pseudo terminal that says it is Kitty: what is sent, and what stays behind."""

import os
import pty
import re
import subprocess
import sys
from pathlib import Path
from select import select

import pytest

import pagereader

CODE = """
from PIL import Image
from pagereader.adapters.terminal.app import BookApp
from tests.adapters.terminal.on_screen import book_of, readings_of, scan_of
answer = {answer!r}
draw = lambda _: Image.new("RGB", (70, 100), "white")
BookApp("accounts.pdf", scan_of(3), lambda _: book_of(readings_of(3)), draw, answer=answer).run()
"""
LEFT = b"\x1b[?1049l"
"""Back to what was on the terminal before."""


def output(answer: bytes, *steps: tuple[bytes, int, bytes], **set_too: str) -> bytes:
    """All that the terminal gets until the program has ended.

    Each step is what to wait for, how many times it has to come, and the key to press then.
    """
    ours, theirs = pty.openpty()
    root = Path(pagereader.__file__).parents[2]
    here = {**os.environ, "PYTHONPATH": f"{root / 'src'}:{root}", "PAGEREADER_NO_SPLASH": "1"}
    here |= {"TERM": "xterm-256color", "COLORTERM": "truecolor", "COLUMNS": "110", "LINES": "32", **set_too}
    command = [sys.executable, "-c", CODE.format(answer=answer)]
    program = subprocess.Popen(command, stdin=theirs, stdout=theirs, stderr=theirs, env=here)
    os.close(theirs)
    got, left = b"", list(steps)
    while select([ours], [], [], 20)[0]:
        try:
            more = os.read(ours, 1 << 16)
        except OSError:
            break
        if not more:
            break
        got += more
        if left and got.count(left[0][0]) >= left[0][1]:
            os.write(ours, left.pop(0)[2])
    os.close(ours)
    assert program.wait(10) == 0
    return got


def test_every_picture_that_was_sent_is_gone_before_the_screens_are() -> None:
    kitty = b"\x1bP>|kitty(0.46.2)\x1b\\\x1b[?62;c"
    got = output(kitty, (b"a=t,f=100", 2, b"2"), (b"a=t,f=100", 5, b"q"))
    sent = set(re.findall(rb"\x1b_Ga=t,f=100,i=(\d+)", got))
    assert len(sent) >= 5, "the two of the result and the three sheets"
    before, _, after = got.partition(LEFT)
    gone = set(re.findall(rb"\x1b_Ga=d,d=I,i=(\d+)", before))
    assert sent <= gone, "one that was still being drawn may be taken out too"
    assert b"\x1b_G" not in after


@pytest.mark.parametrize(
    ("answer", "set_too"),
    [
        (b"", {}),
        (b"\x1b[?1;2c", {}),
        (b"\x1bP>|tmux 3.6a\x1b\\\x1b[?1;2;4c", {}),
        (b"\x1bP>|kitty(0.46.2)\x1b\\\x1b[?62;c", {"NO_COLOR": "1"}),
        (b"\x1bP>|kitty(0.46.2)\x1b\\\x1b[?62;c", {"COLORTERM": "", "TERM": "xterm"}),
    ],
)
def test_a_terminal_that_cannot_show_pictures_gets_none(answer: bytes, set_too: dict[str, str]) -> None:
    last = b"3 pages" if "NO_COLOR" in set_too else b"page 2"
    got = output(answer, (last, 1, b"q"), **set_too)
    assert not re.search(rb"\x1b_G|\x1b\]1337|\x1bP", got)
    assert "\N{UPPER HALF BLOCK}".encode() in got or "NO_COLOR" in set_too
