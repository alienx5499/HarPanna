import pytest
from hypothesis import given
from hypothesis import strategies as st

from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import LOOK_HEIGHT, LOOK_WIDTH, Damage, Region, likeness, picture_key

LOOKS = st.text("0123456789abcdef", min_size=LOOK_WIDTH * LOOK_HEIGHT, max_size=LOOK_WIDTH * LOOK_HEIGHT)


def look(first: int, every: int = 5) -> str:
    """Dark lines on light paper, as a page with a line of writing in every fifth row."""
    return "".join(("1" if row % every == first else "e") * LOOK_WIDTH for row in range(LOOK_HEIGHT))


@pytest.mark.parametrize(
    ("page", "band"), [(0, (0, 1)), (1, (0.5, 0.5)), (1, (0.6, 0.5)), (1, (0, 1.1)), (1, (-0.1, 1))]
)
def test_an_impossible_region_is_refused(page: int, band: tuple[float, float]) -> None:
    with pytest.raises(CannotContinue):
        Region("book", page, band)


def test_the_key_names_everything_that_changes_the_picture() -> None:
    whole, half = Region("book", 1), Region("book", 1, (0.5, 1))
    blurred = Region("book", 1, damage=Damage.BLURRED)
    views = [
        (whole,),
        (half,),
        (blurred,),
        (Region("book", 2),),
        (Region("other", 1),),
        (whole, half),
        (half, whole),
    ]
    assert len({picture_key(view) for view in views}) == len(views)
    assert picture_key([half, blurred]) == "book/1 0.5-1 + book/1 0-1 blurred"


def test_bands_that_are_close_keep_their_own_keys() -> None:
    bands = [(0, 0.1234567), (0, 0.1234568), (0.1234567, 1), (0.1234568, 1)]
    keys = [picture_key([Region("book", 1, band)]) for band in bands]
    assert keys == ["book/1 0-0.1234567", "book/1 0-0.1234568", "book/1 0.1234567-1", "book/1 0.1234568-1"]
    assert picture_key([Region("book", 1, (0.0, 1.0))]) == picture_key([Region("book", 1)]) == "book/1 0-1"


@given(LOOKS, LOOKS)
def test_likeness_has_no_order_and_stays_in_range(one: str, other: str) -> None:
    assert likeness(one, other) == likeness(other, one)
    assert -1.0001 <= likeness(one, other) <= 1.0001
    assert likeness(one, one) == 1


def test_a_shift_and_a_paler_scan_make_no_difference_to_likeness() -> None:
    assert likeness(look(1), look(2)) == pytest.approx(1)
    assert likeness(look(1), look(1).replace("1", "7")) == pytest.approx(1)
    assert likeness(look(1), look(3)) < 0.5
    assert likeness(look(1), look(1, every=7)) < 0.5
    assert likeness(look(1), "e" * LOOK_WIDTH * LOOK_HEIGHT) == 0


@given(LOOKS, st.integers(0, 40), st.integers(-1, 1), st.floats(-1, 1))
def test_only_what_is_less_alike_than_asked_may_be_given_roughly(
    one: str, changed: int, shift: int, least: float
) -> None:
    other = "0" * changed * LOOK_WIDTH + one[changed * LOOK_WIDTH + shift :] + "7" * shift
    other = other[: len(one)].ljust(len(one), "7")
    exact, rough = likeness(one, other), likeness(one, other, least)
    assert rough == exact or max(rough, exact) < least


def test_a_look_of_another_size_is_refused() -> None:
    with pytest.raises(CannotContinue, match="Pin it again"):
        likeness(look(1), "0f")
