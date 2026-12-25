import pytest

from pagereader.domain.answers import Answer, Token
from pagereader.domain.books import Scan, Sheet
from pagereader.domain.handwriting import LITTLE_INK, Hand
from pagereader.domain.pages import Damage, picture_key
from pagereader.domain.questions import LEAST_SURE, has_no_answer, in_doubt, page_number, views, yes_or_no


def said(text: str, *sure: float) -> Answer:
    return Answer(text, tuple(Token("a", probability) for probability in sure), seconds=1, stopped=True)


def test_a_place_is_shown_as_tested() -> None:
    first, second = views(Scan("s", "maths", (Sheet("book", 4), Sheet("other", 5, Damage.TURNED))))
    assert [picture_key(view.regions) for view in first] == [
        "book/4 0-0.26",
        "book/4 0-1",
        "book/4 0-1",
        "book/4 0-0.26 from below",
    ]
    assert picture_key(second.number.regions) == "other/5 0-0.26 turned"
    assert picture_key(second.number_from_below.regions) == "other/5 0-0.26 turned from below"


def test_only_a_doubt_is_asked_about_again() -> None:
    (place,) = views(Scan("s", "maths", (Sheet("book", 4),)))
    assert in_doubt(place, 7, readable=True) == in_doubt(place, 7, readable=None) == []
    assert in_doubt(place, None, readable=True) == [place.number_from_below]
    assert in_doubt(place, 7, readable=False) == [place.kind]
    assert in_doubt(place, None, readable=False) == [place.kind, place.number_from_below]


@pytest.mark.parametrize(
    ("text", "ink", "nothing"),
    [
        ("map", 0, True),
        ("Graph.", 0, True),
        ("writing", LITTLE_INK, False),
        ("", LITTLE_INK, False),
        ("empty", LITTLE_INK, True),
        ("empty", LITTLE_INK - 1, False),
    ],
)
def test_a_page_without_an_answer_is_told_from_a_blurred_one(text: str, ink: int, nothing: bool) -> None:
    assert has_no_answer(said(text, 0.9), Hand("", ink)) is nothing
    assert has_no_answer(said(text, 0.9), None) is (nothing and not ink)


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
