from collections.abc import Sequence
from threading import Barrier

import pytest

from pagereader.application.preparation import EMPTY, attempt_all, prepare_all, prepare_picture
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Picture, Pin, Region, picture_key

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


def test_a_failure_that_comes_again_and_again_is_told_once() -> None:
    def stopped(_: int) -> None:
        raise CannotContinue("The model stopped.")

    with pytest.raises(CannotContinue) as failed:
        attempt_all([1, 2, 3], stopped)
    assert str(failed.value) == "3 of 3 failed:\n- The model stopped."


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


def test_empty_paper_is_pinned_without_a_picture_and_not_drawn_again() -> None:
    drawn: list[Sequence[Region]] = []

    def nothing(regions: Sequence[Region]) -> None:
        drawn.append(regions)

    pins: dict[str, Pin] = {}
    for _ in range(2):
        prepare_picture(REGIONS, pins, (), nothing, lambda _: pytest.fail("kept a picture"), False)
    assert pins == {KEY: EMPTY}
    assert EMPTY.empty
    assert len(drawn) == 1


def test_a_page_that_was_recorded_and_is_now_empty_is_refused() -> None:
    with pytest.raises(CannotContinue, match="--renew"):
        prepare_picture(REGIONS, {KEY: Pin("older", "")}, (), lambda _: None, lambda _: None, False)


def test_only_missing_pictures_are_drawn_and_eight_of_them_at_once() -> None:
    together = Barrier(8, timeout=5)  # fails when fewer than eight are drawn at the same time

    def drawn(regions: Sequence[Region]) -> Picture:
        together.wait()
        return Picture(picture_key(regions), b"", "")

    wanted = [(Region("maths", page),) for page in range(1, 11)]
    here, empty, *missing = map(picture_key, wanted)
    pins, kept = {here: Pin(here), empty: EMPTY}, [here]
    prepare_all([*wanted, *wanted], pins, kept, drawn, lambda picture: kept.append(picture.sha256))
    assert kept == [here, *missing]
    assert list(pins) == [here, empty, *missing]


def test_all_are_drawn_again_when_the_pins_are_renewed() -> None:
    pins, kept = {KEY: Pin("older")}, {"older"}
    prepare_all([REGIONS], pins, kept, draw, lambda picture: kept.add(picture.sha256), renew=True)
    assert pins == {KEY: Pin("drawn-maths")}
