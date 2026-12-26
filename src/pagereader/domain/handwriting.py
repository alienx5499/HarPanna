"""Tells from the shape of the ink how well a page fits the handwriting of its book. No model is asked."""

from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from itertools import repeat
from math import dist, sqrt
from statistics import fmean, median
from typing import TypeIs

from .errors import CannotContinue

TRAITS = 40
"""How many numbers describe a hand."""
FEWEST = 5
"""With fewer written pages nobody can say what is usual for the book."""
MOST_ALIKE = slice(2, 4)
"""A page is compared with the second and the third page most like it, and is itself at 0. A book has pages
of many kinds, so its own page is always like a few others. The first does not count: a stranger's sheet has
two sides."""
LITTLE_INK = 4_000
"""Fewer places on the edge than this are no handwriting. One full line of writing has about 7,000."""


@dataclass(frozen=True)
class Hand:
    """What the shape of the strokes on one page tells of its writer."""

    traits: str
    """Each as two hex digits. They differ much between writers and little between pages of one writer."""
    ink: int
    """How many points on the edges of the strokes were measured."""
    empty: bool = False
    """The paper itself is sharp and nothing is written on it. A blurred page shows no ink either."""
    unmarked: bool = False
    """Nothing darkens the paper around it, though ink was counted: bent rules, a single stroke."""


NOTHING = Hand("", ink=0, empty=True)
"""The hand on empty paper."""


def strangeness(hands: Sequence[Hand | None]) -> list[float | None]:
    """How far each page is from the pages of its book that are most like it. 1 is usual for this book.

    None for a page without handwriting, and for all pages when there is nothing to compare them with.
    """
    written = [hand for hand in hands if _is_written(hand)]
    if len(written) < FEWEST:
        return [None] * len(hands)
    traits = [_traits(hand.traits) for hand in written]
    usual_ink = median(hand.ink for hand in written)
    distances = [
        # Three lines of writing vary more than thirty do, so a page with little ink counts for less.
        fmean(sorted(row)[MOST_ALIKE]) * sqrt(hand.ink / usual_ink)
        for row, hand in zip(_distances(traits), written, strict=True)
    ]
    usual = median(distances)
    if not usual:
        return [None] * len(hands)
    told = iter(distances)
    return [next(told) / usual if _is_written(hand) else None for hand in hands]


def _distances(traits: Sequence[tuple[int, ...]]) -> list[list[float]]:
    """From each page to every page. A to B is as far as B to A, so each pair is measured once."""
    onward = [list(map(dist, repeat(own), traits[place:])) for place, own in enumerate(traits)]
    return [
        [onward[other][place - other] for other in range(place)] + row for place, row in enumerate(onward)
    ]


def _is_written(hand: Hand | None) -> TypeIs[Hand]:
    return hand is not None and hand.ink >= LITTLE_INK


@lru_cache(maxsize=512)  # more pages than one book has
def _traits(traits: str) -> tuple[int, ...]:
    if len(traits) != 2 * TRAITS:
        raise CannotContinue(f"A hand has {len(traits)} digits, not {2 * TRAITS}. Pin it again.")
    return tuple(bytes.fromhex(traits))
