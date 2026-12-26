import pytest

from pagereader.adapters.terminal.art import ArtError, parse

SMALL = "ff0000 00ff00\n\n▀ab\n▄  \n\n120\n000\n\n200\n100\n"


def test_reads_palette_glyphs_and_colours() -> None:
    art = parse(SMALL)

    assert (art.width, art.height) == (3, 2)
    top = art.rows()[0]
    assert top.plain == "▀ab"
    assert [(s.start, str(s.style)) for s in top.spans] == [(0, "#ff0000 on #00ff00"), (1, "#00ff00")]


def test_background_grid_may_be_left_out() -> None:
    assert parse("ff0000\n\n█\n\n1\n").rows()[0].plain == "█"


def test_only_the_first_columns_show_while_it_draws_in() -> None:
    assert [row.plain for row in parse(SMALL).rows(columns=1)] == ["▀  ", "▄  "]


def test_one_colour_can_be_held_back_and_leaves_the_other_half_in_place() -> None:
    art = parse("ff0000 00ff00\n\n▀▀▄█\n\n1210\n\n2100\n").without("#ff0000")

    row = art.rows()[0]
    assert row.plain == "▄▀ █"
    assert [str(s.style) for s in row.spans] == ["#00ff00"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("ff0000\n\nab\n", "foreground"),
        ("ff0000\n\nab\ncd\n\n11\n", "2 rows"),
        ("ff0000\n\nab\n\n1\n", "row 1"),
        ("ff0000\n\nab\nc\n\n11\n1\n", "row 2"),
        ("ff0000\n\nab\n\n12\n", "no palette colour 2"),
        ("ff0000\n\nab\n\n1x\n", "no palette colour x"),
        ("ff000\n\na\n\n1\n", "ff000"),
        ("ff0000\n\na\x1b\n\n11\n", "cannot be printed"),
    ],
)
def test_a_grid_that_does_not_fit_is_refused(text: str, message: str) -> None:
    with pytest.raises(ArtError, match=message):
        parse(text)
