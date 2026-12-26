"""Measures the ink on a page: its shape and where it lies. Colour, paper and printed rules play no part."""

from bisect import bisect_right
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from functools import cache, reduce
from itertools import accumulate
from pathlib import Path

from PIL import Image, ImageFilter
lazy import numpy as np
lazy from numpy.typing import NDArray

from ..domain.handwriting import LITTLE_INK, NOTHING, Hand
from ..domain.pages import LOOK_HEIGHT, LOOK_WIDTH, PAGE_WIDTH

INK = 28
"""Ink is at least this much darker than the paper around it."""
PAPER = 25
"""Radius in pixels of what counts as around it. A pen stroke is about 4 pixels wide."""
RULE = 90
"""A straight line this long is a printed rule. No pen stroke in a word is."""
ALMOST_ALL = 77
"""The share of its pixels that must be ink. Printed lines have small gaps."""
RULED = 5_000
"""So many pixels of sharp printed rules show that the paper is in focus. A blurred page has none."""
EDGE = 30
DIRECTIONS = 24
PAIRS = DIRECTIONS**2
NO_EDGE = -1
STEP = 5
"""Pixels along the edge between the two directions of a pair."""
WIDTHS = 16
"""How many widths of a stroke are told apart, in pixels. The last one is that wide or wider."""
SOFT = 2
"""The blurred edge lies up to this far outside the ink, so this many pixels behind it may still be paper."""
MARGIN, HEAD, FOOT = 40, 0.12, 0.97
"""The scanner's border, the printed page number and the stamp are not handwriting."""
SMALL = 600
MIDDLE, SCALE = 128, 8
"""Turn a trait into one byte. Pages of one writer differ by about 1 in a trait, so by 8 steps."""
LEARNED = Path(__file__).with_name("hand_traits.npy")
"""The usual share of each pair and width, and what they say about each trait. See data/handwriting."""
SMUDGE, SMUDGE_WIDTH = 4, 350
"""Writing darkens the paper around it by more than this, also where a blur hides every stroke."""
FEW_SMUDGES = 0.03
"""Empty paper has at most 0.017 of its area darkened, a blurred page of writing 0.07 or more."""
FULL = 99
"""Percentile of the ink that counts as black, so one blot does not make the writing pale."""

type Mask = NDArray[np.bool_]
type Shares = NDArray[np.float64]
type Places = NDArray[np.intp]


def measure(page: Image.Image) -> tuple[str, Hand | None]:
    """The look and the hand of one page that was drawn PAGE_WIDTH wide.

    The look is a small copy of the ink alone, because all pages of a book share their rules and stamps.
    With little ink there is none, and the hand is None when the ink cannot be told from the paper.
    """
    grey = page.convert("L")
    ink, ruled = written_ink(grey)
    shares, edge = turns(ink)
    if edge >= LITTLE_INK:
        return _look(ink), Hand(_traits(shares), edge, unmarked=_unmarked(grey))
    return "", NOTHING if ruled >= RULED or _unmarked(grey) else None


def written_ink(grey: Image.Image) -> tuple[Mask, int]:
    """The ink without the printed rules, on the straightened page, and how much the rules were."""
    greys, pixels = grey.histogram(), grey.width * grey.height
    paper = (nth(greys, (pixels - 1) // 2) + nth(greys, pixels // 2)) // 2
    ink = _ink(_written_part(grey.rotate(_skew(grey), Image.Resampling.BICUBIC, fillcolor=paper)))
    rules = _rules(ink)
    ruled = int(np.count_nonzero(ink & rules))
    ink &= ~rules
    ink &= ~_rules(ink.T).T
    return ink, ruled


def nth(histogram: Sequence[int], place: int) -> int:
    """The value at this place, counted from 0, if every counted pixel stood in a sorted row."""
    return bisect_right(list(accumulate(histogram)), place)


def turns(ink: Mask) -> tuple[Shares, int]:
    """What the edge of the ink is like, and how long it is.

    First how often each pair of directions follows each other on it, then how often each direction has
    each width of stroke behind it. Both as the root of the share.
    """
    smooth = _grey(ink).filter(ImageFilter.GaussianBlur(1.2))
    down, right = np.gradient(np.asarray(smooth, np.float32))  # Halves of whole numbers, so exact.
    edge = np.flatnonzero(np.square(right) + np.square(down) > EDGE**2)
    y, x = np.divmod(edge, ink.shape[1])
    angle = np.mod(np.arctan2(down.ravel()[edge], right.ravel()[edge], dtype=float), 2 * np.pi)
    here = np.minimum((angle / (2 * np.pi) * DIRECTIONS).astype(int), DIRECTIONS - 1)
    direction = np.full(ink.size, NO_EDGE, np.int8)
    direction[edge] = here
    along = angle + np.pi / 2
    there = direction[_at(y + STEP * np.sin(along), x + STEP * np.cos(along), ink)]
    on = there != NO_EDGE
    pairs = here[on] * DIRECTIONS + there[on]
    widths = here * WIDTHS + _widths(ink, y, x, angle)
    return np.concatenate([_roots(pairs, PAIRS), _roots(widths, DIRECTIONS * WIDTHS)]), len(edge)


def _widths(ink: Mask, y: Places, x: Places, inward: Shares) -> Places:
    """How many pixels of ink lie behind each place on the edge, up to WIDTHS - 1."""
    flat, down, right = ink.ravel(), np.sin(inward), np.cos(inward)
    wide = np.zeros(len(y), int)
    for step in range(1, SOFT + 1):
        wide += flat[_at(y + step * down, x + step * right, ink)]
    # Further in, the first pixel of paper ends the stroke, so only the places still in ink are followed.
    still = np.arange(len(y))
    for step in range(SOFT + 1, WIDTHS):
        still = still[flat[_at(y[still] + step * down[still], x[still] + step * right[still], ink)]]
        wide[still] += 1
    return wide


def _at(rows: Shares, columns: Shares, ink: Mask) -> Places:
    """The nearest pixel to each point, counted row by row. Never off the page."""
    height, width = ink.shape
    row = np.clip(np.rint(rows).astype(int), 0, height - 1)
    places: Places = row * width + np.clip(np.rint(columns).astype(int), 0, width - 1)
    return places


def _roots(seen: Places, kinds: int) -> Shares:
    return np.sqrt(np.bincount(seen, minlength=kinds) / max(1, len(seen)))


def _traits(shares: Shares) -> str:
    usual, weights = _learned()
    traits: Shares = np.rint((shares - usual) @ weights * SCALE) + MIDDLE
    return bytes(np.clip(traits, 0, 255).astype(np.uint8)).hex()


@cache
def _learned() -> tuple[Shares, Shares]:
    table = np.load(LEARNED).astype(float)
    return table[0], table[1:].T


def _written_part(grey: Image.Image) -> Image.Image:
    return grey.crop((MARGIN, int(grey.height * HEAD), PAGE_WIDTH - MARGIN, int(grey.height * FOOT)))


def _unmarked(grey: Image.Image) -> bool:
    """Empty paper, also when the scan is too soft to show a single stroke."""
    part = _written_part(grey)
    small = part.resize((SMUDGE_WIDTH, round(part.height * SMUDGE_WIDTH / part.width)), Image.Resampling.BOX)
    around = np.asarray(small.filter(ImageFilter.BoxBlur(PAPER)), float)
    soft = np.asarray(small.filter(ImageFilter.GaussianBlur(SMUDGE)), float)
    return float(np.mean(around - soft > SMUDGE)) < FEW_SMUDGES


def _look(ink: Mask) -> str:
    """One hex digit per pixel, row by row, dark where there is much ink."""
    small = _grey(ink).resize((LOOK_WIDTH, LOOK_HEIGHT), Image.Resampling.BOX)
    # Smoothed, because a line of writing that moves by half a pixel would change the copy too much.
    amount = np.asarray(small.filter(ImageFilter.GaussianBlur(1)), float)
    shade = np.clip(amount / max(1, np.percentile(amount, FULL)) * 15.99, 0, 15).astype(int)
    return "".join(f"{15 - each:x}" for each in shade.ravel())


def _grey(mask: Mask) -> Image.Image:
    return Image.fromarray(mask.astype(np.uint8) * 255)


def _ink(grey: Image.Image) -> Mask:
    around = np.asarray(grey.filter(ImageFilter.BoxBlur(PAPER)), np.int16)
    dark: Mask = np.asarray(grey, np.int16) < around - INK
    return dark


def _skew(grey: Image.Image) -> float:
    """How far to turn the page so that its lines run level."""
    ink = _ink(grey.resize((SMALL, round(grey.height * SMALL / grey.width))))
    small = _grey(ink)

    def rows(angle: float) -> float:
        turned = np.asarray(small.rotate(angle))[40:-40, 60:-60]
        return float(np.square(np.diff(turned.sum(axis=1, dtype=np.int64))).sum())

    with ThreadPoolExecutor(4) as pool:

        def best(angles: Sequence[float]) -> float:
            return angles[int(np.argmax(list(pool.map(rows, angles))))]

        rough = best(range(-10, 11))
        return best([rough + fifth / 5 for fifth in range(-4, 5)])


def _rules(ink: Mask) -> Mask:
    """The pixels that belong to a long line across the page."""
    count = ink.astype(np.uint8)
    # The ink on the line that starts at each pixel: on 2 pixels, on 3 times 2, on 3 times 6, on 5 times 18.
    for times, long in ((2, 1), (3, 2), (3, 6), (5, 18)):
        starts = max(0, count.shape[1] - long * (times - 1))
        count = reduce(np.add, [count[:, long * at :][:, :starts] for at in range(times)])
    rule = np.zeros_like(ink)
    rule[:, : count.shape[1]] = count >= ALMOST_ALL
    # Every third pixel of the line, up to its last three. Each step doubles what is marked so far.
    for along in (3, 6, 12, 24, 42):
        rule[:, along:] |= rule[:, :-along]
    return rule
