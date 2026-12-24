import pytest

from pagereader.domain.answers import Answer, Token
from pagereader.domain.books import Scan, Sheet
from pagereader.domain.pages import Damage, picture_key
from pagereader.domain.questions import CARRIES_ON, LEAST_SURE, page_number, views, yes_or_no


def said(text: str, *sure: float) -> Answer:
    return Answer(text, tuple(Token("a", probability) for probability in sure), seconds=1, stopped=True)


def test_a_place_is_shown_as_tested() -> None:
    first, second = views(Scan("s", "maths", (Sheet("book", 4), Sheet("other", 5, Damage.TURNED))))
    assert first.carries_on is None
    assert [picture_key(view.regions) for view in first] == ["book/4 0-0.26", "book/4 0-0.34", "book/4 0-1"]
    assert second.carries_on is not None
    assert second.carries_on.question == CARRIES_ON
    assert picture_key(second.carries_on.regions) == "book/4 0.5-1 + other/5 0.04-0.54 turned"
    assert all(view.regions[-1].damage is Damage.TURNED for view in second)


@pytest.mark.parametrize(
    ("text", "number"),
    [("7", 7), ("27.", 27), (" 32 ", 32), ("none", None), ("321", None), ("0909", None), ("Page 7", None)],
)
def test_a_page_number_has_one_or_two_digits(text: str, number: int | None) -> None:
    assert page_number(said(text, 0.9)) == number


@pytest.mark.parametrize(
    ("text", "sure", "meaning"),
    [
        ("Yes. The", LEAST_SURE, True),
        ("Yes. The", LEAST_SURE - 0.01, None),
        ("No. The", LEAST_SURE, False),
        ("no", LEAST_SURE - 0.01, None),
        ("Cannot tell", 0.9, None),
        ("Not sure", 0.9, None),
        ("", 0.9, None),
    ],
)
def test_the_first_word_decides_when_it_is_sure(text: str, sure: float, meaning: bool | None) -> None:
    # Only the first word counts: the second is much less sure here.
    assert yes_or_no(said(text, sure, 0.001)) is meaning


def test_an_answer_without_a_probability_tells_nothing() -> None:
    assert yes_or_no(said("Yes")) is None
