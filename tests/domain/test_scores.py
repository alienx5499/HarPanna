import pytest
from hypothesis import given
from hypothesis import strategies as st

from pagereader.domain.cases import Verdict
from pagereader.domain.errors import CannotContinue
from pagereader.domain.scores import Score, Speed


def test_score_counts_each_verdict() -> None:
    score = Score.of([Verdict.RIGHT, Verdict.RIGHT, Verdict.WRONG, Verdict.FALSE_ALARM])
    assert (score.right, score.wrong, score.false_alarms, score.total) == (2, 1, 1, 4)


def test_interval_matches_a_published_wilson_example() -> None:
    # 81 of 263: Newcombe (1998), Statistics in Medicine 17, table I, method 3.
    low, high = Score(right=81, wrong=182, false_alarms=0).interval
    assert (round(low, 4), round(high, 4)) == (0.2553, 0.3662)


@given(st.integers(0, 500), st.integers(0, 500), st.integers(0, 500))
def test_interval_holds_the_measured_rate(right: int, wrong: int, false_alarms: int) -> None:
    score = Score(right, wrong, false_alarms)
    low, high = score.interval
    assert 0 <= low <= high <= 1
    if score.total:
        assert low - 1e-9 <= right / score.total <= high + 1e-9


def test_speed_counts_all_questions_asked_about_a_page() -> None:
    speed = Speed(pages=2, seconds=(1.0, 2.0, 3.0, 4.0))
    assert speed.pages_per_minute == 12
    assert speed.cost_per_1000_pages(price_per_hour=3.6) == pytest.approx(5.0)


def test_percentiles() -> None:
    speed = Speed(pages=101, seconds=tuple(float(n) for n in range(101)))
    assert (speed.percentile(50), speed.percentile(95)) == (50, 95)
    assert Speed(pages=1, seconds=(2.0,)).percentile(95) == 2


def test_speed_without_measured_time_is_refused() -> None:
    with pytest.raises(CannotContinue):
        Speed(pages=1, seconds=())
