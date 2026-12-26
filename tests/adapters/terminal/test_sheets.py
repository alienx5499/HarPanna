import pytest

from pagereader.adapters.terminal.sheets import GAP, HIGH, WIDE, grid

LYING, UPRIGHT = 1.37 * 2.1, 0.71 * 2.1
"""Width of a page over its height, both in cells: the Hindi book, and most paper."""


@pytest.mark.parametrize("shape", [LYING, UPRIGHT])
@pytest.mark.parametrize("room", [(106, 25), (136, 33), (61, 28), (76, 17)])
@pytest.mark.parametrize("count", [1, 12, 33, 40])
def test_the_whole_book_is_there_and_every_page_is_whole(
    count: int, room: tuple[int, int], shape: float
) -> None:
    width, height = room
    size = grid(count, width, height, shape)
    assert -(-count // size.columns) * size.lines <= height
    assert size.columns * (size.wide + GAP) - GAP <= width
    assert size.lines > size.high, "the line needs a row of its own"
    # Cells are coarse, so a sheet may be a little too wide or too narrow for the page. It is never cut.
    assert size.wide == WIDE or abs(size.wide - size.high * shape) <= max(1, size.high * shape / 5)


def test_a_book_that_does_not_fit_gets_the_smallest_sheets_and_scrolls() -> None:
    size = grid(99, 56, 8, UPRIGHT)
    assert (size.columns, size.wide, size.high) == (7, WIDE, HIGH)


def test_the_pages_of_the_hindi_book_are_large_enough_to_see_their_writing() -> None:
    assert grid(33, 106, 25, LYING) == (7, 12, 4, 5)
