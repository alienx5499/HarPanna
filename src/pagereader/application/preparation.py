from collections.abc import Callable, Container, Iterable, Mapping, MutableMapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from ..domain.errors import CannotContinue
from ..domain.handwriting import NOTHING
from ..domain.pages import Picture, Pin, Region, picture_key

EMPTY = Pin("empty paper", hand=NOTHING)
"""Stands for every view with nothing on the paper. No picture of it is kept and no reader is asked."""
AT_ONCE = 8
"""Pictures drawn at the same time."""


def attempt_all[Item](items: Sequence[Item], action: Callable[[Item], None]) -> None:
    """Try every item, then report all failures together."""
    failures: list[str] = []
    for item in items:
        try:
            action(item)
        except CannotContinue as error:
            failures.append(str(error))
    if failures:
        # A model that stopped fails in the same way for every question, so each reason is told once.
        reasons = dict.fromkeys(failures)
        raise CannotContinue("\n- ".join([f"{len(failures)} of {len(items)} failed:", *reasons]))


def pinned(regions: Sequence[Region], pins: Mapping[str, Pin]) -> Pin:
    key = picture_key(regions)
    if key not in pins:
        raise CannotContinue(f"{key} has no pinned picture. Run `fetch` on this set first.")
    return pins[key]


def prepare_all(
    wanted: Iterable[tuple[Region, ...]],
    pins: MutableMapping[str, Pin],
    kept: Container[str],
    draw: Callable[[Sequence[Region]], Picture | None],
    keep: Callable[[Picture], None],
    renew: bool = False,
) -> None:
    """Prepare every picture that is not here yet, several at a time. They are kept in the order given."""
    due = [
        regions
        for regions in dict.fromkeys(wanted)
        if renew or not _prepared(pins.get(picture_key(regions)), kept)
    ]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        drawn = {regions: pool.submit(draw, regions) for regions in due}

        def finished(regions: Sequence[Region]) -> Picture | None:
            return drawn.pop(tuple(regions)).result()  # removed here, so it is freed once saved

        try:
            attempt_all(
                due, partial(prepare_picture, pins=pins, kept=kept, draw=finished, keep=keep, renew=renew)
            )
        finally:
            pool.shutdown(cancel_futures=True)  # after Ctrl-C nothing new is started


def _prepared(recorded: Pin | None, kept: Container[str]) -> bool:
    return recorded is not None and (recorded == EMPTY or recorded.sha256 in kept)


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
    if _prepared(recorded, kept) and not renew:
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
