import pytest

from pagereader.adapters.terminal.art import NONE
from pagereader.adapters.terminal.letters import PEG, large

COLOURS = "#f4f5f7", "#5b6570", "#ff7a6b"


@pytest.mark.parametrize("said", ["Hold this book", "This book can go to a marker"])
def test_the_shadow_of_a_letter_does_not_touch_the_next_one(said: str) -> None:
    apart = 0
    for art in large(said, 106, COLOURS, pegs=False) or []:
        columns = zip(*art.glyphs, *art.bg, strict=True)
        apart += len("".join(" " if set(column) <= {" ", NONE} else "#" for column in columns).split())
    assert apart == len(said.replace(" ", ""))


def test_only_a_book_to_hold_hangs_on_pegs() -> None:
    for pegs in (True, False):
        (art,) = large("Hold this book", 106, COLOURS, pegs=pegs) or []
        assert any(PEG in row for row in art.fg) == pegs


def test_words_without_room_or_with_other_letters_are_not_drawn() -> None:
    assert large("Hold this book", 20, COLOURS, pegs=True) is None
    assert large("Zurich", 106, COLOURS, pegs=True) is None
