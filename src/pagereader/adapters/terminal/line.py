"""The line the pages hang on, each by two pegs. Red pegs hold what a person should look at."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from rich.segment import Segment
from rich.style import Style
from textual.strip import Strip
from textual.theme import Theme

from .look import INK_ON_PAPER, PAPER, SOFT_SHADOW
from .pictures import Rows

ROPE, PEG, WIDE_PEG = "─", "╂", "█"
"""The line runs on behind a peg. The wide ones mark a page, so they can be told without colours."""
LOW_PEG, LOW_WIDE_PEG = "┰", "▆"
"""The same where a sheet of the line above ends right over them."""
STRIP = {4: ("▀▀▀ ", "███ ", 1), 3: ("▝▀▘", "▐█▌", 1), 2: ("▀ ", "█ ", 0)}
"""A page of the whole book by its columns: the sheet, the sheet when it is shown, and where its peg is."""
RIGHT_EDGE, LOWER_EDGE = "▎", "▔"
"""The shadow of white paper on a light terminal."""


@dataclass(frozen=True)
class Hung:
    """One place on the line."""

    label: str
    wide: int
    rows: Rows = ()
    """The sheet. Without one the place is empty."""
    look: bool = False
    now: bool = False
    chosen: bool = False


def spread(width: int, wide: int, count: int) -> list[int]:
    """Where places of this width begin, so that they reach from one edge to the other."""
    return [round(at * (width - wide) / max(1, count - 1)) for at in range(count)]


def hang(
    places: Sequence[tuple[int, Hung]], high: int, width: int, theme: Theme, *, below: bool = True
) -> list[Strip]:
    """The line with its pegs, and the sheets. Each place says where it begins.

    The labels are `below` the sheets, or on the line, between the pegs.
    """
    grey, shadow = Style(color=theme.secondary), Style(color=SOFT_SHADOW)
    rope, label = [], []
    sheets: list[list[Segment]] = [[] for _ in range(high)]
    end = 0
    for begin, place in places:
        between = Segment(" " * (begin - end))
        rope += [Segment(ROPE * (begin - end), grey), *_pegs(place, theme, grey, said=not below)]
        label += [between, *_label(place, theme)]
        for row, sheet in enumerate(sheets):
            sheet += [between, *(place.rows[row] if place.rows else [Segment(" " * place.wide)])]
        end = begin + place.wide
        if place.rows and not theme.dark and end < width:
            for sheet in sheets:
                sheet.append(Segment(RIGHT_EDGE, shadow))
            rope.append(Segment(ROPE, grey))
            label.append(Segment(" "))
            end += 1
    rope.append(Segment(ROPE * (width - end), grey))
    return [Strip(line) for line in (rope, *sheets, *([label] if below else []))]


def _pegs(place: Hung, theme: Theme, grey: Style, *, said: bool) -> list[Segment]:
    first = place.wide // 8
    room = place.wide - 2 * first - 2
    words, style = _said(place, theme)
    text = f" {words} " if len(words) + 2 <= room else words[:room]
    left = (room - len(text)) // 2
    middle = [Segment(text, style), Segment(ROPE * (room - left - len(text)), grey)]
    peg = Segment(ROPE, grey)
    if place.look or place.now:
        colour = theme.error if place.look else theme.primary
        peg = Segment(LOW_WIDE_PEG if said else WIDE_PEG, Style(color=colour))
    elif place.rows:
        peg = Segment(LOW_PEG if said else PEG, grey)
    ends = Segment(ROPE * first, grey)
    between = [Segment(ROPE * left, grey), *middle] if said else [Segment(ROPE * room, grey)]
    return [ends, peg, *between, peg, ends]


def _said(place: Hung, theme: Theme) -> tuple[str, Style]:
    here = place.chosen or place.now
    colour = theme.primary if here else theme.error if place.look else theme.secondary
    behind = theme.variables["chosen"] if place.chosen else None
    words = f"▌{place.label} " if place.chosen else place.label
    return words, Style(color=colour, bold=here or place.look, bgcolor=behind)


def _label(place: Hung, theme: Theme) -> list[Segment]:
    text, style = _said(place, theme)
    room = max(0, place.wide - len(text))
    edge = LOWER_EDGE if place.rows and not theme.dark else " "
    left, right = (Segment(edge * part, Style(color=SOFT_SHADOW)) for part in (room // 2, room - room // 2))
    return [left, Segment(text[: place.wide], style), right]


def whole_book(
    count: int, shown: Collection[int], look: Collection[int], width: int, theme: Theme
) -> list[Strip]:
    """All pages as one thin line. The shown ones are brighter. Nothing when it does not fit."""
    step = min(max(STRIP), width // count)
    if step not in STRIP:
        return []
    grey, bright = Style(color=theme.secondary), Style(color=PAPER if theme.dark else INK_ON_PAPER)
    sheet, whole, at = STRIP[step]
    red, plain = Segment(WIDE_PEG, Style(color=theme.error)), Segment(ROPE, grey)
    before, after = Segment(ROPE * at, grey), Segment(ROPE * (step - at - 1), grey)
    rope, sheets = [], []
    for page in range(1, count + 1):
        rope += [before, red if page in look else plain, after]
        sheets.append(Segment(whole, bright) if page in shown else Segment(sheet, grey))
    return [Strip([*rope, Segment(ROPE * (width - step * count), grey)]), Strip(sheets)]
