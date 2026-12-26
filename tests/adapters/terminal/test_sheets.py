import pytest

from pagereader.adapters.terminal.sheets import GAP, Mark, grid, progress_marks, result_marks
from pagereader.application.book_check import Seen


def test_the_first_page_that_waits_is_the_one_being_read() -> None:
    pages = [Seen(1, None, waits=False), Seen(2, 3, waits=False), Seen(3, 4, waits=True), Seen(4, None, True)]
    assert progress_marks(pages) == [Mark.READ, Mark.READ, Mark.NOW, Mark.WAITS]


def test_at_the_end_only_the_flagged_pages_stand_out() -> None:
    pages = [Seen(place, place, waits=False) for place in range(1, 5)]
    assert result_marks(pages, {2, 3}) == [Mark.READ, Mark.LOOK, Mark.LOOK, Mark.READ]


def test_every_mark_can_be_told_without_colours() -> None:
    assert len({mark.value[0] for mark in Mark}) == len(Mark)


@pytest.mark.parametrize("count", [1, 12, 33, 40])
def test_a_large_window_shows_the_whole_book_as_upright_sheets(count: int) -> None:
    size = grid(count, 106, 25)
    rows = -(-count // size.columns)
    assert rows * size.lines <= 25
    assert size.columns * (size.wide + GAP) - GAP <= 106
    assert size.wide < 2 * size.high  # a letter is twice as high as wide


@pytest.mark.parametrize("count", [40, 99])
def test_a_small_window_gets_flat_sheets_as_wide_as_it_is(count: int) -> None:
    assert grid(count, 56, 8) == (7, 6, 2, 2)


def test_flat_sheets_get_an_empty_line_when_there_is_room() -> None:
    assert grid(40, 76, 18).lines == 3
