from collections.abc import Sequence

import pytest

from pagereader.application.preparation import attempt_all, prepare_picture
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Picture, Pin, Region

REGIONS, KEY = (Region("maths", 1),), "maths/1 0-1"


def draw(regions: Sequence[Region]) -> Picture:
    return Picture(f"drawn-{regions[0].document}", b"", "")


def test_every_item_is_tried_and_all_failures_are_listed() -> None:
    done: list[int] = []

    def only_odd(number: int) -> None:
        if number % 2 == 0:
            raise CannotContinue(f"{number} is even")
        done.append(number)

    with pytest.raises(CannotContinue, match=r"(?s)2 of 5 .*2 is even.*4 is even"):
        attempt_all([1, 2, 3, 4, 5], only_odd)
    assert done == [1, 3, 5]


@pytest.mark.parametrize(
    ("pinned", "kept", "renew", "after"),
    [
        (None, set(), False, "drawn-maths"),
        ("drawn-maths", set(), False, "drawn-maths"),
        ("older", {"older"}, False, "older"),
        ("older", {"older"}, True, "drawn-maths"),
    ],
)
def test_pins(pinned: str | None, kept: set[str], renew: bool, after: str) -> None:
    pins = {KEY: Pin(pinned, "")} if pinned else {}
    prepare_picture(REGIONS, pins, kept, draw, lambda picture: kept.add(picture.sha256), renew)
    assert pins == {KEY: Pin(after, "")}
    assert after in kept


def test_a_picture_that_differs_from_its_pin_is_refused() -> None:
    kept: set[str] = set()
    with pytest.raises(CannotContinue, match="--renew"):
        prepare_picture(
            REGIONS, {KEY: Pin("older", "")}, kept, draw, lambda picture: kept.add(picture.sha256), False
        )
    assert not kept
