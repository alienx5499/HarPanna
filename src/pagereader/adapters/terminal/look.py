"""Colours of the terminal screens. Letters and background stay the terminal's own.

The bars and the chosen row are that background, moved a little towards the letters. The one bright thing on
every screen is the paper. Red (error) says "look here" and blue (primary) "you are here", both rarely.
"""

from dataclasses import replace

from textual.color import Color
from textual.theme import BUILTIN_THEMES, Theme

PAPER, INK_ON_PAPER, RULED, PEN = "#f4f5f7", "#14202c", "#b9d3e6", "#26348f"
WHITE_PAPER = "#ffffff"
"""On a light terminal, where a grey shadow tells the sheet from the background."""
SHADOW, SOFT_SHADOW = "#5b6570", "#b4bcc5"
"""Behind the large letters, on a dark and on a light terminal. The soft one is also behind the sheets."""
DARK, LIGHT = "#101317", "#ffffff"
"""The background of a terminal that did not tell its own."""


def theme(background: str | None) -> Theme:
    behind = Color.parse(background or DARK)
    light = behind.brightness > 0.5
    letters = Color.parse("#000000" if light else "#ffffff")
    bar, chosen, thin = (behind.blend(letters, share).hex for share in (0.06, 0.12, 0.2))
    plain = BUILTIN_THEMES["ansi-light" if light else "ansi-dark"]
    return replace(
        plain,
        name="paper",
        primary="#25338f" if light else "#8ec5f0",
        error="#b0201a" if light else "#ff7a6b",
        secondary="#3f4f5d" if light else "#8b95a1",
        variables=plain.variables | {"bar": bar, "chosen": chosen, "thin": thin},
    )
