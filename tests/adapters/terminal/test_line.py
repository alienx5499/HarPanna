from dataclasses import replace

import pytest
from rich.segment import Segment
from textual.strip import Strip

from pagereader.adapters.terminal.line import Hung, hang, spread, whole_book
from pagereader.adapters.terminal.look import DARK, LIGHT, theme

DARK_THEME, LIGHT_THEME = theme(DARK), theme(LIGHT)
SHEET = [[Segment("x" * 12)]] * 2
PAGE = Hung("7", 12, SHEET)


def lines(strips: list[Strip]) -> list[str]:
    return [strip.text for strip in strips]


def colour(strip: Strip, of: str) -> str | None:
    found = {part.style.color.name for part in strip if of in part.text and part.style and part.style.color}
    assert len(found) == 1
    return found.pop()


def test_a_page_hangs_on_the_line_by_two_pegs_and_its_number_is_below() -> None:
    assert lines(hang([(2, PAGE)], 2, 16, DARK_THEME)) == [
        "───╂────────╂───",
        "  xxxxxxxxxxxx",
        "  xxxxxxxxxxxx",
        "       7      ",
    ]


def test_the_number_of_a_small_sheet_is_on_the_line() -> None:
    top, *sheet = lines(hang([(0, PAGE)], 2, 12, DARK_THEME, below=False))
    assert top == "─┰── 7 ───┰─"
    assert len(sheet) == 2


@pytest.mark.parametrize(
    ("place", "top"),
    [
        (Hung("7", 12), "──── 7 ─────"),
        (replace(PAGE, now=True), "─▆── 7 ───▆─"),
        (replace(PAGE, look=True), "─▆── 7 ───▆─"),
        (Hung("missing", 12, look=True), "─▆missing─▆─"),
        (replace(PAGE, chosen=True), "─┰─ ▌7  ──┰─"),
    ],
)
def test_every_state_can_be_told_without_colours(place: Hung, top: str) -> None:
    assert lines(hang([(0, place)], 2, 12, DARK_THEME, below=False))[0] == top


def test_red_says_look_here_and_blue_you_are_here() -> None:
    def pegs(place: Hung) -> str | None:
        return colour(hang([(0, place)], 2, 12, DARK_THEME)[0], "█")

    assert pegs(replace(PAGE, look=True)) == DARK_THEME.error
    assert pegs(replace(PAGE, now=True)) == DARK_THEME.primary


def test_a_light_terminal_shows_where_white_paper_ends() -> None:
    top, first, _, below = lines(hang([(0, PAGE)], 2, 14, LIGHT_THEME))
    assert first == "x" * 12 + "▎"
    assert below == "▔▔▔▔▔7▔▔▔▔▔▔ "
    assert len(top) == 14


def test_sheets_reach_from_one_edge_to_the_other() -> None:
    assert spread(106, 12, 7) == [0, 16, 31, 47, 63, 78, 94]
    assert spread(40, 12, 1) == [0]


@pytest.mark.parametrize("width", [20, 30, 40])
def test_in_the_whole_book_a_red_peg_stands_over_the_middle_of_its_sheet(width: int) -> None:
    rope, sheets = lines(whole_book(10, {4}, {4}, width, DARK_THEME))
    peg = rope.index("█")
    assert len(rope) == width and rope.count("█") == 1
    step = width // 10
    sheet = sheets[3 * step : 4 * step]
    halves = "".join({"█": "##", "▐": " #", "▌": "# ", " ": "  "}[letter] for letter in sheet)
    middle = 3 * step + (halves.index("#") + halves.rindex("#") + 1) / 4
    assert middle == peg + 0.5


def test_a_book_that_is_too_long_for_one_line_has_none() -> None:
    assert whole_book(99, {1}, {1}, 106, DARK_THEME) == []
