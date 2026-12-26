import asyncio

from PIL import Image
from textual.strip import Strip

from pagereader.adapters.terminal.album import NARROWEST, Album
from pagereader.adapters.terminal.asking import Way
from pagereader.adapters.terminal.paper import ink, numbered, outlined, ruled
from pagereader.adapters.terminal.pictures import Pictures, Rows


def lines(rows: Rows) -> list[str]:
    return [Strip(row).text for row in rows]


def written_above() -> Image.Image:
    """Lines of writing on the upper half of a page."""
    page = Image.new("RGB", (300, 300), "#e8e8f0")
    for y in range(10, 140, 12):
        page.paste("#303050", (0, y, 300, y + 2))
    return page


def test_the_lines_of_a_sheet_are_dark_where_the_page_has_writing() -> None:
    above, below = ink(written_above(), 6, 2)
    assert min(above) > 0.5 and max(below) < 0.1
    first, second = (row[2].style for row in ruled(6, 2, [above, below]))
    assert first and first.color and first.color.triplet
    assert second and second.color and second.color.triplet
    assert sum(first.color.triplet) < sum(second.color.triplet)


def test_grey_scans_are_no_writing() -> None:
    assert max(map(max, ink(Image.new("RGB", (300, 300), "#707070"), 6, 2))) == 0


def test_the_printed_number_is_in_the_corner() -> None:
    assert lines(numbered(ruled(8, 2), 13)) == ["─────13 ", "────────"]
    assert lines(numbered(ruled(8, 2), 113)) == ["────113 ", "────────"]
    assert lines(numbered(ruled(8, 2), None)) == ["────────"] * 2


def test_a_sheet_without_colours_has_an_edge() -> None:
    assert lines(outlined(8, 3, 13)) == ["│    13│", "│      │", "└──────┘"]
    assert lines(outlined(8, 2)) == ["│      │", "└──────┘"]


def test_a_page_that_lies_the_other_way_hangs_as_narrow_as_it_is() -> None:
    def wide(size: tuple[int, int], way: Way | None) -> int:
        pictures = Pictures(way, lambda _: None, lambda: (10, 20))
        album = Album(1, lambda _: Image.new("RGB", size, "white"), pictures)
        drawn = asyncio.run(album.small(1, 12, 4, light=False))
        album.close()
        return Strip(drawn.rows[0]).cell_length

    for way in (None, Way.PIECES):
        assert wide((150, 100), way) == 12
        assert wide((80, 100), way) == 6
        assert wide((20, 100), way) == NARROWEST
