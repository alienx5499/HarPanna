import re
from base64 import b64decode
from collections.abc import Sequence
from io import BytesIO

from PIL import Image
from rich.segment import Segment
from textual.strip import Strip

from pagereader.adapters.terminal.asking import Way
from pagereader.adapters.terminal.pictures import CELL, MARKS, Drawn, Pictures

RED, BLUE = (255, 0, 0), (0, 0, 255)


def page(width: int = 80, height: int = 80) -> Image.Image:
    """The upper half red, the lower half blue."""
    picture = Image.new("RGB", (width, height), RED)
    picture.paste(BLUE, (0, height // 2, width, height))
    return picture


def pictures(way: Way | None) -> tuple[Pictures, list[str]]:
    sent: list[str] = []
    return Pictures(way, sent.append, lambda: (10, 20)), sent


def close(point: object, colour: tuple[int, int, int]) -> bool:
    """The pieces are JPEG, which moves colours a little."""
    return isinstance(point, tuple) and all(
        abs(one - other) < 8 for one, other in zip(point, colour, strict=True)
    )


def text(row: Sequence[Segment]) -> str:
    return "".join(segment.text for segment in row)


def shown(sequence: str) -> Image.Image:
    return Image.open(BytesIO(b64decode(sequence.rpartition(":")[2].rstrip("\x07"))))


def test_every_mark_is_another_one() -> None:
    assert len(MARKS) == len(set(MARKS)) == 297
    assert (MARKS[0], MARKS[1], MARKS[42], MARKS[296]) == ("\u0305", "\u030d", "\u059c", "\U0001d244")


def test_the_whole_picture_goes_out_once_and_then_only_letters_for_its_cells() -> None:
    made, sent = pictures(Way.CELLS)
    drawn = made.draw(page(), 8, 4)
    first, *more = re.findall("\x1b_G([^;\x1b]*);([^\x1b]*)\x1b\\\\", "".join(sent))
    number = drawn.number
    assert first[0] == f"a=t,f=100,i={number},q=2,m={int(bool(more))}"
    assert Image.open(BytesIO(b64decode("".join(data for _, data in [first, *more])))).size == (80, 80)
    assert sent[-1].endswith(f"\x1b_Ga=p,U=1,i={number},c=8,r=4,q=2\x1b\\")
    assert [text(row) for row in drawn.rows] == [
        "".join(CELL + MARKS[row] + MARKS[column] for column in range(8)) for row in range(4)
    ]
    style = drawn.rows[0][0].style
    assert style and style.color and style.color.triplet
    assert int(style.color.triplet.hex[1:], 16) == number
    assert Strip(drawn.rows[0]).cell_length == 8


def test_a_large_picture_goes_out_in_parts_of_the_size_kitty_takes() -> None:
    made, sent = pictures(Way.CELLS)
    made.draw(Image.effect_noise((400, 400), 100).convert("RGB"), 40, 20)
    parts = re.findall("\x1b_G([^;\x1b]*);([^\x1b]*)\x1b\\\\", "".join(sent))
    assert len(parts) > 2 and all(len(data) <= 4096 for _, data in parts)
    assert [keys[-3:] for keys, _ in parts] == ["m=1"] * (len(parts) - 1) + ["m=0"]


def test_pieces_go_out_where_the_letters_are() -> None:
    made, sent = pictures(Way.PIECES)
    rows = [Strip(row) for row in made.draw(page(), 8, 4).rows]
    assert not sent
    assert made.sent("no picture") == "no picture"

    def out(strip: Strip) -> str:
        part = strip._segments[0]
        assert part.style
        return made.sent(f"left {Strip.render_style(part.style, part.text, 3)} right")  # type: ignore[arg-type]

    whole = out(rows[0])
    assert whole.startswith("left \x1b[8X\x1b]1337;File=inline=1;size=") and whole.endswith("\x1b[8C right")
    assert ";width=8;height=1;preserveAspectRatio=0;doNotMoveCursor=1:" in whole
    assert CELL not in whole
    assert close(shown(whole.partition("\x1b[8C")[0]).getpixel((40, 10)), RED)
    cut = out(rows[3].crop(6, 8))
    assert ";width=2;" in cut and shown(cut.partition("\x1b[2C")[0]).size == (20, 20)
    assert close(shown(cut.partition("\x1b[2C")[0]).getpixel((5, 5)), BLUE)


def test_a_page_of_another_shape_is_whole_and_has_paper_around_it() -> None:
    paper = (0xF4, 0xF5, 0xF7)
    made, _ = pictures(Way.PIECES)

    def points(drawn: Drawn, *places: tuple[int, int]) -> list[object]:
        picture = made._kept[drawn.number or 0].picture
        return [picture.getpixel(place) for place in places]

    long = made.draw(page(80, 160), 8, 4)
    assert points(long, (40, 2), (40, 77), (5, 40), (75, 40)) == [RED, BLUE, paper, paper]
    short = made.draw(page(80, 40), 8, 4)
    assert points(short, (2, 2), (77, 38), (40, 79)) == [RED, BLUE, paper]


def test_a_page_as_low_as_a_line_is_still_a_picture() -> None:
    made, _ = pictures(Way.PIECES)
    assert made._kept[made.draw(page(1200, 2), 6, 2).number or 0].picture.size == (60, 40)


def test_on_a_light_terminal_the_paper_ends_in_an_edge() -> None:
    made, _ = pictures(Way.PIECES)
    white = Image.new("RGB", (80, 80), "white")
    drawn = [made.draw(white, 8, 4, edge=edge).number or 0 for edge in (False, True)]
    last = [made._kept[number].picture.getpixel((40, 79)) for number in drawn]
    assert last == [(255, 255, 255), (0xB4, 0xBC, 0xC5)]


def test_nothing_is_left_in_the_terminal() -> None:
    made, sent = pictures(Way.CELLS)
    one, two = made.draw(page(), 8, 4), made.draw(page(), 8, 4)
    del sent[:]
    made.forget(one)
    assert sent == [f"\x1b_Ga=d,d=I,i={one.number},q=2\x1b\\"]
    assert made.close() == f"\x1b_Ga=d,d=I,i={two.number},q=2\x1b\\"
    del sent[:]
    made.forget(two)
    made.forget(made.draw(page(), 8, 4))
    assert not sent, "the screens are gone, so this would end up in the shell"


def test_without_a_way_nothing_goes_out_and_half_blocks_are_drawn() -> None:
    made, sent = pictures(None)
    drawn = made.draw(page(), 8, 4)
    assert [text(row) for row in drawn.rows] == ["▀" * 8] * 4
    made.forget(drawn)
    assert not sent and made.close() == ""
