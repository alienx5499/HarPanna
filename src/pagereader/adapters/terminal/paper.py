"""A page as a small sheet of ruled paper, for terminals that cannot show its picture."""

import textwrap
from collections.abc import Sequence

from PIL import Image, ImageFilter
from rich.segment import Segment
from rich.style import Style
from textual.color import Color
from textual.strip import Strip

from .look import INK_ON_PAPER, PAPER, PEN, RULED, WHITE_PAPER
from .pictures import Rows

FULL = 0.16
"""The share of a line that a pen darkens on a page full of writing."""
DARKER = 40
"""How much darker than the paper around it a point must be to count as ink. The other side shines through
less than that."""
MEASURED = 300
"""Points across the page when its ink is measured."""

type Ink = Sequence[Sequence[float]]
"""For each cell of the sheet how much is written there, from 0 to 1."""


def ink(picture: Image.Image, columns: int, rows: int) -> Ink:
    grey = picture.convert("L").resize(
        (MEASURED, max(1, MEASURED * picture.height // picture.width)), Image.Resampling.BOX
    )
    paper = grey.filter(ImageFilter.GaussianBlur(12)).tobytes()
    dark = bytes(255 * (here < around - DARKER) for here, around in zip(grey.tobytes(), paper, strict=True))
    shares = Image.frombytes("L", grey.size, dark).resize((columns, rows), Image.Resampling.BOX).tobytes()
    return [
        [min(1.0, share / 255 / FULL) for share in shares[at : at + columns]]
        for at in range(0, len(shares), columns)
    ]


def ruled(columns: int, rows: int, written: Ink | None = None, *, light: bool = False) -> Rows:
    """An empty sheet, or one whose lines are as dark as the ink in that part of the page."""
    paper = WHITE_PAPER if light else PAPER
    line, pen = Color.parse(RULED), Color.parse(PEN)
    return [
        [
            Segment("─", Style(color=line.blend(pen, amount).hex, bgcolor=paper))
            for amount in (written[row] if written else [0.0] * columns)
        ]
        for row in range(rows)
    ]


def written(words: str, columns: int, rows: int) -> Rows:
    """A sheet that says something, in the middle."""
    lines = textwrap.wrap(words, columns)[:rows]
    above = (rows - len(lines)) // 2
    lines = [""] * above + lines + [""] * (rows - above - len(lines))
    style = Style(color=INK_ON_PAPER, bgcolor=PAPER)
    return [[Segment(line.center(columns), style)] for line in lines]


def numbered(rows: Rows, number: int | None, *, light: bool = False) -> Rows:
    """The sheet with its printed number in the top right corner."""
    if number is None:
        return rows
    first = Strip(rows[0])
    corner = Segment(
        f"{number:>2} ", Style(color=INK_ON_PAPER, bgcolor=WHITE_PAPER if light else PAPER, bold=True)
    )
    return [[*first.crop(0, first.cell_length - len(corner.text)), corner], *rows[1:]]


def outlined(columns: int, rows: int, number: int | None = None) -> Rows:
    """Without colours a sheet has an edge instead."""
    inside = columns - 2
    first = f"{number or '':>{inside}}"
    middle = [f"│{first if row == 0 else ' ' * inside}│" for row in range(rows - 1)]
    return [[Segment(line)] for line in [*middle, f"└{'─' * inside}┘"]]
