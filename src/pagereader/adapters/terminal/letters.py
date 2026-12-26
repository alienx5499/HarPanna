"""The verdict in large letters, cut like the name in the opening: a grey shadow, and pegs that hold it."""

from collections.abc import Sequence
from functools import cache
from pathlib import Path

from .art import NONE, Art

BETWEEN, SPACE = 2, 4
"""Points between two letters, where the shadow of the first one ends, and between two words."""
LETTER, SHADOW, PEG = "123"
"""Their numbers in the palette."""
OVER = 2
"""Points that a peg stands above the letter it holds."""


@cache
def _letters() -> dict[str, list[str]]:
    """Each letter as rows of points, from the top of a capital down."""
    letters: dict[str, list[str]] = {}
    rows: list[str] = []
    for row in Path(__file__).with_name("letters.txt").read_text(encoding="utf-8").splitlines():
        if row.isalpha():
            letters[row] = rows = []
        else:
            rows.append(row)
    for rows in letters.values():
        while not rows[-1]:
            rows.pop()
    return letters


def _points(words: Sequence[str]) -> list[str]:
    """The words as rows of points, all of them equally long."""
    made: list[str] = []
    height = max(len(_letters()[letter]) for word in words for letter in word)
    for y in range(height):
        row = []
        for word in words:
            shapes = [_letters()[letter] for letter in word]
            parts = [(shape[y] if y < len(shape) else "").ljust(max(map(len, shape))) for shape in shapes]
            row.append((" " * BETWEEN).join(parts))
        made.append((" " * SPACE).join(row))
    return made


def large(said: str, width: int, colours: tuple[str, str, str], *, pegs: bool) -> list[Art] | None:
    """One picture for each line. None when a letter is not there or a word is too wide.

    `colours` are those of the letters, their shadow and the pegs.
    """
    if not set(said) <= {*_letters(), " "}:
        return None
    lines: list[list[str]] = []
    for word in said.split():
        if lines and len(_points([*lines[-1], word])[0]) < width:
            lines[-1].append(word)
        else:
            lines.append([word])
    made = [_cut(line, colours, pegs=pegs and line is lines[0]) for line in lines]
    return made if all(each.width <= width for each in made) else None


def _cut(words: Sequence[str], colours: tuple[str, str, str], *, pegs: bool) -> Art:
    rows = _points(words)
    top = OVER if pegs else 0
    wide, high = len(rows[0]) + 1, top + len(rows) + 1
    points = {
        (x, y + top): LETTER for y, row in enumerate(rows) for x, point in enumerate(row) if point == "#"
    }
    points = {(x + 1, y + 1): SHADOW for x, y in points} | points
    if pegs:
        last = len(rows[0]) - max(map(len, _letters()[words[-1][-1]]))
        points |= {(x + step, y): PEG for x in (0, last) for step in (0, 1) for y in range(OVER + 1)}

    def cell(x: int, y: int) -> tuple[str, str, str]:
        upper, lower = points.get((x, y), NONE), points.get((x, y + 1), NONE)
        if upper == lower:
            return (" ", NONE, NONE) if upper == NONE else ("█", upper, NONE)
        return ("▄", lower, NONE) if upper == NONE else ("▀", upper, lower)

    cells = [[cell(x, y) for x in range(wide)] for y in range(0, high, 2)]
    glyphs, fg, bg = (tuple("".join(each[part] for each in row) for row in cells) for part in range(3))
    return Art(colours, glyphs, fg, bg)
