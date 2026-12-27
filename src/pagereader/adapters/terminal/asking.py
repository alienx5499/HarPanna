"""Asks the terminal for its background and its name, before the screens start."""

import os
import re
import termios
import tty
from enum import Enum
from select import select

ASK = b"\x1b]11;?\x07\x1b[>q\x1b[c"
"""The colour of the background, the name, then what kind of terminal it is. Every terminal answers the last
one, so nobody waits for a terminal that does not know the others."""
KIND = re.compile(rb"\x1b\[\?[0-9;]*c")
COLOUR = re.compile(rb"\]11;rgb:([0-9a-f]+)/([0-9a-f]+)/([0-9a-f]+)", re.IGNORECASE)
NAME = re.compile(rb"\x1bP>\|(\w+)[ (](\d+)\.?(\d*)")
PATIENCE = 0.5
"""Seconds until a terminal that says nothing at all is left alone."""


class Way(Enum):
    """How a terminal takes a picture."""

    CELLS = "whole, and then letters that say which cell shows which part"
    PIECES = "in pieces, each at the place of the cursor"


CAN = {
    b"kitty": ((0, 28), Way.CELLS),
    b"ghostty": ((1, 0), Way.CELLS),
    b"iTerm2": ((3, 6), Way.CELLS),
    b"WezTerm": ((0, 0), Way.PIECES),
}
"""The terminals with sharp pictures, since which version, and how. The names are asked for because WezTerm
says yes to the question of Kitty, but does not know its letters. Tmux gives its own name, so inside it there
are none."""


def background(answer: bytes) -> str | None:
    """The colour like #101317, or None when the terminal did not tell."""
    if not (found := COLOUR.search(answer)):
        return None
    return "#" + "".join(f"{int(part, 16) * 255 // int('f' * len(part), 16):02x}" for part in found.groups())


def way(answer: bytes) -> Way | None:
    """None when this terminal gets no pictures."""
    found = NAME.search(answer)
    if not found or found[1] not in CAN:
        return None
    since, how = CAN[found[1]]
    return how if (int(found[2]), int(found[3] or 0)) >= since else None


def ask(keys: int, screen: int = 2) -> bytes:
    """What the terminal answers. The keys may come from `< /dev/tty`, where nothing can be written, so it is
    asked where the screens are drawn, on the error output."""
    answer, before = b"", termios.tcgetattr(keys)
    try:
        tty.setcbreak(keys)
        os.write(screen, ASK)
        while not KIND.search(answer) and select([keys], [], [], PATIENCE)[0]:
            answer += os.read(keys, 1024)
    finally:
        termios.tcsetattr(keys, termios.TCSAFLUSH, before)
    return answer
