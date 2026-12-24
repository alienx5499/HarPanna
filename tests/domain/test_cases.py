import pytest
from hypothesis import given
from hypothesis import strategies as st

from pagereader.domain.cases import NOTHING, Verdict, judge


@pytest.mark.parametrize(
    ("answer", "truth", "verdict"),
    [
        ("7", "7", Verdict.RIGHT),
        (" None. ", NOTHING, Verdict.RIGHT),
        ("8", "7", Verdict.WRONG),
        ("17", "7", Verdict.WRONG),
        (NOTHING, "7", Verdict.WRONG),
        ("", "7", Verdict.WRONG),
        ("7", NOTHING, Verdict.FALSE_ALARM),
        ("", NOTHING, Verdict.WRONG),
    ],
)
def test_judge(answer: str, truth: str, verdict: Verdict) -> None:
    assert judge(answer, truth) is verdict


@given(st.text(), st.text())
def test_a_false_alarm_needs_a_truth_of_nothing(answer: str, truth: str) -> None:
    assert (judge(answer, truth) is Verdict.FALSE_ALARM) <= (judge(NOTHING, truth) is Verdict.RIGHT)


@given(st.text())
def test_repeating_the_truth_is_right(truth: str) -> None:
    assert judge(truth, truth) is Verdict.RIGHT
