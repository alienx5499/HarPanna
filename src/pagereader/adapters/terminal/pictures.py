"""Pictures of pages as lines of text: sharp in a terminal that can show them, half blocks elsewhere.

A sharp picture is sent once. In the lines each of its cells is the letter U+10EEEE with a mark for the row
and one for the column, and the colour of the letter is the number of the picture. Kitty calls these letters
Unicode placeholders. They are text, so whatever is written over them takes that part of the picture away.
See https://sw.kovidgoyal.net/kitty/graphics-protocol/ and https://iterm2.com/documentation-images.html
"""

import re
from base64 import b64encode
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from io import BytesIO
from random import randrange
from threading import Lock

from PIL import Image
from rich.color import Color
from rich.segment import Segment
from rich.style import Style

from .asking import Way
from .look import PAPER, SOFT_SHADOW

type Rows = Sequence[Sequence[Segment]]

CELL = "\U0010eeee"
PART = 4096
"""Letters of a picture in one message, the most that Kitty takes."""
INK = 2
"""How much further from the paper every half block is pushed, or shrunk handwriting fades away."""


def _marks(ranges: str) -> str:
    ends = [[int(end, 16) for end in each.split("-")] for each in ranges.split()]
    return "".join(chr(code) for each in ends for code in range(each[0], each[-1] + 1))


MARKS = _marks(
    "305 30d-30e 310 312 33d-33f 346 34a-34c 350-352 357 35b 363-36f 483-487 592-595 597-599 59c-5a1 5a8-5a9 "
    "5ab-5ac 5af 5c4 610-617 657-65b 65d-65e 6d6-6dc 6df-6e2 6e4 6e7-6e8 6eb-6ec 730 732-733 735-736 73a 73d "
    "73f-741 743 745 747 749-74a 7eb-7f1 7f3 816-819 81b-823 825-827 829-82d 951 953-954 f82-f83 f86-f87 "
    "135d-135f 17dd 193a 1a17 1a75-1a7c 1b6b 1b6d-1b73 1cd0-1cd2 1cda-1cdb 1ce0 1dc0-1dc1 1dc3-1dc9 "
    "1dcb-1dcc 1dd1-1de6 1dfe 20d0-20d1 20d4-20d7 20db-20dc 20e1 20e7 20e9 20f0 2cef-2cf1 2de0-2dff a66f "
    "a67c-a67d a6f0-a6f1 a8e0-a8f1 aab0 aab2-aab3 aab7-aab8 aabe-aabf aac1 fe20-fe26 10a0f 10a38 1d185-1d189 "
    "1d1aa-1d1ad 1d242-1d244"
)
"""The mark for each row and column, counted from 0: rowcolumn-diacritics.txt of Kitty."""
LETTERS = re.compile(rf"\x1b\[38;2;(\d+);(\d+);(\d+)m((?:{CELL}..)+)\x1b\[0m")


@dataclass(frozen=True)
class Drawn:
    rows: Rows
    number: int | None = None
    """The number of a sharp picture."""


@dataclass
class _Kept:
    picture: Image.Image
    columns: int
    rows: int
    pieces: dict[tuple[int, int, int], str] = field(default_factory=dict)


class Pictures:
    def __init__(
        self, way: Way | None, send: Callable[[str], object], cell: Callable[[], tuple[int, int]]
    ) -> None:
        """`cell` gives the pixels of one cell now, because a person can change the size of the letters."""
        self._way, self._send, self._cell = way, send, cell
        self._next = randrange(1, 1 << 23)  # another program may have pictures in the same terminal
        self._kept: dict[int, _Kept] = {}
        self._closed = False
        self._sending = Lock()

    @property
    def sharp(self) -> bool:
        return self._way is not None

    @property
    def ratio(self) -> float:
        """The height of a cell over its width. A half block counts as square."""
        wide, high = self._cell() if self.sharp else (1, 2)
        return high / wide

    def draw(self, picture: Image.Image, columns: int, rows: int, *, edge: bool = False) -> Drawn:
        """The picture in this many cells, with an `edge` below when the paper is as light as the terminal.

        It takes some time, so it is not for the thread of the screens.
        """
        columns, rows = min(columns, len(MARKS)), min(rows, len(MARKS))
        if not self._way:
            return Drawn(_half_blocks(picture, columns, rows))
        wide, high = self._cell()
        sheet = _on_paper(picture, columns * wide, rows * high, edge=edge)
        with self._sending:
            number = self._next = self._next + 1
            self._kept[number] = _Kept(sheet, columns, rows)
        if self._way is Way.PIECES:
            for row in range(rows):
                self._piece(number, row, 0, columns)
        else:
            self._transmit(number, sheet, columns, rows)
        style = Style(color=Color.from_rgb(number >> 16, number >> 8 & 255, number & 255))
        lines = [
            "".join(CELL + MARKS[row] + MARKS[column] for column in range(columns)) for row in range(rows)
        ]
        return Drawn([[Segment(line, style)] for line in lines], number)

    def forget(self, drawn: Drawn) -> None:
        if drawn.number in self._kept:
            del self._kept[drawn.number]
            if self._way is Way.CELLS and not self._closed:
                self._send(_forgotten(drawn.number))

    def close(self) -> str:
        """What takes the last pictures out of the terminal. Nothing is sent after it."""
        with self._sending:
            self._closed = True
            return "".join(map(_forgotten, self._kept)) if self._way is Way.CELLS else ""

    def sent(self, output: str) -> str:
        """The output of the screens as this terminal needs it."""
        if self._way is not Way.PIECES or CELL not in output:
            return output
        return LETTERS.sub(self._in_pieces, output)

    def _in_pieces(self, letters: re.Match[str]) -> str:
        red, green, blue = map(int, letters.group(1, 2, 3))
        cells = letters[4]
        columns = len(cells) // 3
        piece = self._piece(
            red << 16 | green << 8 | blue, MARKS.index(cells[1]), MARKS.index(cells[2]), columns
        )
        return f"\x1b[{columns}X{piece}\x1b[{columns}C"

    def _piece(self, number: int, row: int, column: int, columns: int) -> str:
        if (kept := self._kept.get(number)) is None:  # forgotten a moment ago
            return ""
        place = row, column, columns
        if place not in kept.pieces:
            wide, high = kept.picture.width / kept.columns, kept.picture.height / kept.rows
            edges = (column * wide, row * high, (column + columns) * wide, (row + 1) * high)
            left, top, right, bottom = map(round, edges)
            piece = _packed(kept.picture.crop((left, top, right, bottom)), "JPEG", quality=85)
            kept.pieces[place] = (
                f"\x1b]1337;File=inline=1;size={len(piece)};width={columns};height=1;"
                f"preserveAspectRatio=0;doNotMoveCursor=1:{b64encode(piece).decode()}\x07"
            )
        return kept.pieces[place]

    def _transmit(self, number: int, sheet: Image.Image, columns: int, rows: int) -> None:
        data = b64encode(_packed(sheet, "PNG", compress_level=1)).decode()
        parts = [data[at : at + PART] for at in range(0, len(data), PART)]
        more = [int(part is not parts[-1]) for part in parts]
        keys = [f"a=t,f=100,i={number},q=2,", *["q=2,"] * (len(parts) - 1)]
        messages = [f"\x1b_G{key}m={m};{part}\x1b\\" for key, m, part in zip(keys, more, parts, strict=True)]
        with self._sending:
            if not self._closed:
                self._send("".join(messages) + f"\x1b_Ga=p,U=1,i={number},c={columns},r={rows},q=2\x1b\\")


def _forgotten(number: int) -> str:
    return f"\x1b_Ga=d,d=I,i={number},q=2\x1b\\"


def _packed(picture: Image.Image, kind: str, **how: int) -> bytes:
    file = BytesIO()
    picture.save(file, kind, **how)
    return file.getvalue()


def _on_paper(picture: Image.Image, width: int, height: int, *, edge: bool) -> Image.Image:
    """The whole page, with paper beside or below it when it has another shape than the sheet."""
    long = max(1, round(width * picture.height / picture.width))
    if abs(long - height) < 0.08 * height:  # Only because cells are coarse: no eye sees the difference.
        long = height
    fits = min(1.0, height / long)
    smaller = min(1.0, picture.width / (width * fits))
    size, page = (
        (max(1, round(wide * smaller)), max(1, round(high * smaller)))
        for wide, high in ((width, height), (width * fits, long * fits))
    )
    sheet = Image.new("RGB", size, PAPER)
    shown = picture.convert("RGB").resize(page, Image.Resampling.LANCZOS)
    sheet.paste(shown, ((size[0] - page[0]) // 2, 0))
    if edge:
        thin = max(1, size[1] // 60)
        sheet.paste(SOFT_SHADOW, (0, size[1] - thin, *size))
    return sheet


def _half_blocks(picture: Image.Image, width: int, rows: int) -> Rows:
    """Two square pixels in each cell: the upper one is the character, the lower one its background."""
    small = picture.convert("RGB").resize((width, 2 * rows), Image.Resampling.BOX)
    greys = small.convert("L").histogram()
    paper, seen = 0, greys[0]
    while seen < 0.7 * width * 2 * rows:  # The grey that 7 pixels in 10 are not lighter than.
        paper += 1
        seen += greys[paper]
    small = small.point([max(0, min(255, paper - (paper - value) * INK)) for value in range(256)] * 3)
    data = small.tobytes()
    colours = [f"#{data[at : at + 3].hex()}" for at in range(0, len(data), 3)]
    return [
        [Segment("▀", Style(color=colours[top + x], bgcolor=colours[top + width + x])) for x in range(width)]
        for top in range(0, len(colours), 2 * width)
    ]
