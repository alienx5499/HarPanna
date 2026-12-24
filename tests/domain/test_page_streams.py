import pytest
from hypothesis import given
from hypothesis import strategies as st

from pagereader.domain.page_streams import NEW, SAME, Breaks, pairs
from pagereader.domain.pages import picture_key

COUNTS = st.integers(0, 400)


def test_every_two_neighbours_of_a_stream_are_a_pair() -> None:
    cases = pairs({"7": ["letter", "memo", "memo"], "8": ["letter"]}, {"letter": 2, "memo": 1})
    assert [(case.id, picture_key(case.regions), case.truth) for case in cases] == [
        ("7-2", "letter-0/1 0-1 + letter-1/1 0-1", SAME),
        ("7-3", "letter-1/1 0-1 + memo-0/1 0-1", NEW),
        # The same document twice in a row starts anew, as in the benchmark.
        ("7-4", "memo-0/1 0-1 + memo-0/1 0-1", NEW),
        ("8-2", "letter-0/1 0-1 + letter-1/1 0-1", SAME),
    ]
    assert [case.group for case in cases[:2]] == ["same document", "new document"]


def test_breaks_are_counted_from_what_was_said() -> None:
    said = [("No.", NEW), ("no", NEW), ("Yes", NEW), ("The", NEW), ("no", SAME), ("yes", SAME), ("The", SAME)]
    breaks = Breaks.of(said)
    # "The" is no clear answer. The benchmark then takes the page as going on.
    assert breaks == Breaks(found=2, missed=2, invented=1)
    assert (breaks.precision, breaks.recall) == (2 / 3, 1 / 2)
    assert breaks.f1 == pytest.approx(4 / 7)


@given(COUNTS, COUNTS, COUNTS)
def test_f1_is_the_harmonic_mean_and_lies_in_its_interval(found: int, missed: int, invented: int) -> None:
    breaks = Breaks(found, missed, invented)
    low, high = breaks.f1_interval
    assert 0 <= low <= breaks.f1 + 1e-9
    assert breaks.f1 - 1e-9 <= high <= 1
    if found:
        assert breaks.f1 == pytest.approx(2 / (1 / breaks.precision + 1 / breaks.recall))


def test_the_interval_is_the_one_of_a_known_example() -> None:
    # s = 50 of 100 has the Wilson interval 0.4038 to 0.5962.
    low, high = Breaks(50, 25, 25).f1_interval
    assert low == pytest.approx(0.5753, abs=1e-4)
    assert high == pytest.approx(0.7470, abs=1e-4)
