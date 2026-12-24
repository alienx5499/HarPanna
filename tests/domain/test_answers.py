import pytest

from pagereader.domain.answers import Answer, Question, Token
from pagereader.domain.errors import CannotContinue


def test_probability_of_an_answer_is_the_product_of_its_tokens() -> None:
    answer = Answer("no 7", (Token("no", 0.5), Token(" 7", 0.5)), seconds=1.0, stopped=True)
    assert answer.probability == 0.25
    assert Answer("none", (), seconds=1.0, stopped=True).probability is None


@pytest.mark.parametrize(("limit", "given"), [(0, None), (5, "")])
def test_a_question_that_allows_no_answer_is_refused(limit: int, given: str | None) -> None:
    with pytest.raises(CannotContinue):
        Question("Which page?", limit, given)
