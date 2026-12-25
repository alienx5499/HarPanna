from collections.abc import Callable, Container, Mapping, MutableMapping, Sequence

from ..domain.errors import CannotContinue
from ..domain.handwriting import NOTHING
from ..domain.pages import LOOK_HEIGHT, LOOK_WIDTH, Picture, Pin, Region, picture_key

EMPTY = Pin("empty paper", "0" * (LOOK_WIDTH * LOOK_HEIGHT), NOTHING)
"""Stands for every view with nothing on the paper. No picture of it is kept and no reader is asked."""


def attempt_all[Item](items: Sequence[Item], action: Callable[[Item], None]) -> None:
    """Try every item before giving up, so one run shows everything that is wrong."""
    failures: list[str] = []
    for item in items:
        try:
            action(item)
        except CannotContinue as error:
            failures.append(str(error))
    if failures:
        raise CannotContinue("\n- ".join([f"{len(failures)} of {len(items)} failed:", *failures]))


def pinned(regions: Sequence[Region], pins: Mapping[str, Pin]) -> Pin:
    key = picture_key(regions)
    if key not in pins:
        raise CannotContinue(f"{key} has no pinned picture. Run `fetch` on this set first.")
    return pins[key]


def prepare_picture(
    regions: Sequence[Region],
    pins: MutableMapping[str, Pin],
    kept: Container[str],
    draw: Callable[[Sequence[Region]], Picture | None],
    keep: Callable[[Picture], None],
    renew: bool,
) -> None:
    """Draw and keep a picture, and pin it. Recorded answers are found by its hash.

    `draw` gives None where the paper is empty.
    """
    key = picture_key(regions)
    recorded = pins.get(key)
    if recorded and (recorded == EMPTY or recorded.sha256 in kept) and not renew:
        return
    picture = draw(regions)
    pin = picture.pin if picture else EMPTY
    if recorded and recorded.sha256 != pin.sha256 and not renew:
        raise CannotContinue(
            f"{key}: this machine draws a different picture than the recorded one. "
            "Use `fetch --renew`, then `evaluate --live` for every reader."
        )
    if picture:
        keep(picture)
    pins[key] = pin
