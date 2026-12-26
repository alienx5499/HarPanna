"""Block art kept in a text file: a line of hex colours, the glyphs, then a grid of colour codes for the
glyphs and, if wanted, one for what is behind them. A code is 0 for none or the number of a colour."""

import re
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

from rich.text import Text

FOLDER = Path(__file__).parent
NONE = "0"
FLIPPED = {"▀": "▄", "▄": "▀"}


class ArtError(ValueError):
    """The file does not describe a picture."""


@dataclass(frozen=True)
class Art:
    palette: tuple[str, ...]
    glyphs: tuple[str, ...]
    fg: tuple[str, ...]
    bg: tuple[str, ...]

    @property
    def width(self) -> int:
        return len(self.glyphs[0])

    @property
    def height(self) -> int:
        return len(self.glyphs)

    def _style(self, codes: tuple[str, str]) -> str:
        front, back = ("" if code == NONE else self.palette[int(code) - 1] for code in codes)
        return f"{front} on {back}".strip() if back else front

    def rows(self, columns: int | None = None) -> list[Text]:
        """One line of text for each row. Cells past `columns` are blank, so nothing moves as it grows."""
        shown = self.width if columns is None else max(0, min(columns, self.width))
        lines = []
        for glyphs, fg, bg in zip(self.glyphs, self.fg, self.bg, strict=True):
            line = Text(no_wrap=True)
            cells = zip(glyphs[:shown], fg[:shown], bg[:shown], strict=True)
            for codes, run in groupby(cells, key=lambda cell: cell[1:]):
                line.append("".join(glyph for glyph, _, _ in run), self._style(codes))
            line.append(" " * (self.width - shown))
            lines.append(line)
        return lines

    def without(self, colour: str) -> Art:
        """The same picture with one colour not yet drawn. A half block keeps its other half."""
        hidden = {str(n) for n, known in enumerate(self.palette, 1) if f"#{known[1:]}" == colour}

        def cell(glyph: str, fg: str, bg: str) -> tuple[str, str, str]:
            bg = NONE if bg in hidden else bg
            if fg not in hidden:
                return glyph, fg, bg
            if bg != NONE and glyph in FLIPPED:
                return FLIPPED[glyph], bg, NONE
            return " ", NONE, NONE

        rows = [
            [cell(*c) for c in zip(*row, strict=True)]
            for row in zip(self.glyphs, self.fg, self.bg, strict=True)
        ]
        glyphs, fg, bg = (tuple("".join(c[part] for c in row) for row in rows) for part in range(3))
        return Art(self.palette, glyphs, fg, bg)


def _check(name: str, glyphs: list[str], codes: list[str], colours: int) -> None:
    if len(codes) != len(glyphs):
        raise ArtError(f"the glyphs have {len(glyphs)} rows, the {name} codes {len(codes)} rows")
    known = {NONE, *(str(n) for n in range(1, colours + 1))}
    for number, (row, code) in enumerate(zip(glyphs, codes, strict=True), 1):
        if len(row) != len(code):
            raise ArtError(f"row {number}: {len(row)} glyphs, {len(code)} {name} codes")
        if wrong := set(code) - known:
            raise ArtError(
                f"row {number}: {name} code {min(wrong)}, but there is no palette colour {min(wrong)}"
            )


def parse(text: str) -> Art:
    blocks = [block.split("\n") for block in text.rstrip("\n").split("\n\n")]
    if len(blocks) not in (3, 4):
        raise ArtError("expected colours, glyphs, foreground codes and background codes, a blank line apart")
    head, glyphs, fg, *rest = blocks
    bg = rest[0] if rest else [NONE * len(row) for row in glyphs]
    colours = " ".join(head).split()
    if len(colours) > 9 or not all(re.fullmatch("[0-9a-fA-F]{6}", c) for c in colours):
        raise ArtError(f"the first line holds up to 9 colours like ff7a6b, not {' '.join(colours)}")
    for number, row in enumerate(glyphs, 1):
        if not row or len(row) != len(glyphs[0]) or not row.isprintable():
            raise ArtError(f"row {number}: empty, not as wide as row 1, or holds what cannot be printed")
    _check("foreground", glyphs, fg, len(colours))
    _check("background", glyphs, bg, len(colours))
    return Art(tuple(f"#{c.lower()}" for c in colours), tuple(glyphs), tuple(fg), tuple(bg))


def load(name: str) -> Art | None:
    """The picture in the file of this name beside this module, or None when there is no such file."""
    file = FOLDER / name
    return parse(file.read_text(encoding="utf-8")) if file.is_file() else None
