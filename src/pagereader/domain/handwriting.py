"""Tells from the shape of the ink how well a page fits the handwriting of its book. No model is asked."""

from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from math import dist, sqrt
from statistics import median

from .errors import CannotContinue

DIRECTIONS = 24
PAIRS = DIRECTIONS**2
FEWEST = 5
"""With fewer written pages nobody can say what is usual for the book."""


@dataclass(frozen=True)
class Hand:
    """How the edge of the ink turns on one page, which depends on the writer more than on the words."""

    turns: str
    """For each pair of directions, a few pixels apart, how often it occurs: its root, two hex digits each."""
    ink: int
    """How many places on the edge were measured."""


def strangeness(hands: Sequence[Hand | None]) -> list[float | None]:
    """How far each page is from the other pages of its book. 1 is usual for this book.

    None for a page without ink, and for all pages when there is nothing to compare them with.
    """
    written = [hand for hand in hands if hand]
    if len(written) < FEWEST:
        return [None] * len(hands)
    shares = [_shares(hand.turns) for hand in written]
    total = [sum(column) for column in zip(*shares, strict=True)]
    others = len(written) - 1
    usual_ink = median(hand.ink for hand in written)
    distances = [
        # Three lines of writing vary more than thirty, so they count for less.
        dist(own, [(all_ - one) / others for all_, one in zip(total, own, strict=True)])
        * sqrt(hand.ink / usual_ink)
        for own, hand in zip(shares, written, strict=True)
    ]
    usual = median(distances)
    if not usual:
        return [None] * len(hands)
    told = iter(distances)
    return [next(told) / usual if hand else None for hand in hands]


@lru_cache(maxsize=512)  # more pages than one book has
def _shares(turns: str) -> tuple[int, ...]:
    if len(turns) != 2 * PAIRS:
        raise CannotContinue(f"A hand has {len(turns)} digits, not {2 * PAIRS}. Pin it again.")
    return tuple(bytes.fromhex(turns))
