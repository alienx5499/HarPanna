"""Asks the terminal whether its background is light."""

import os
import re
import termios
import tty
from select import select

ASK = b"\x1b]11;?\x07\x1b[c"
"""The colour of the background, then what kind of terminal it is. Every terminal answers the second one, so
nobody waits for a terminal that does not know the first."""
KIND = re.compile(rb"\x1b\[\?[0-9;]*c")
COLOUR = re.compile(rb"\]11;rgb:([0-9a-f]+)/([0-9a-f]+)/([0-9a-f]+)", re.IGNORECASE)
PATIENCE = 0.5
"""Seconds until a terminal that says nothing at all counts as dark."""


def is_light(answer: bytes) -> bool:
    """Whether dark text reads better on this background. Dark when the terminal did not tell."""
    if not (found := COLOUR.search(answer)):
        return False
    red, green, blue = (int(part, 16) / int("f" * len(part), 16) for part in found.groups())
    return 0.299 * red + 0.587 * green + 0.114 * blue > 0.5


def ask_background(terminal: int) -> bytes:
    """What the terminal behind this file descriptor answers."""
    answer, before = b"", termios.tcgetattr(terminal)
    try:
        tty.setcbreak(terminal)
        os.write(terminal, ASK)
        while not KIND.search(answer) and select([terminal], [], [], PATIENCE)[0]:
            answer += os.read(terminal, 1024)
    finally:
        termios.tcsetattr(terminal, termios.TCSAFLUSH, before)
    return answer
