"""Measures the ink on a page: its shape and where it lies. Colour, paper and printed rules play no part."""

from functools import cache
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageFilter

from ..domain.handwriting import LITTLE_INK, NOTHING, Hand
from ..domain.pages import LOOK_HEIGHT, LOOK_WIDTH, PAGE_WIDTH

INK = 28
"""Ink is at least this much darker than the paper around it."""
PAPER = 25
"""Radius in pixels of what counts as around it. A pen stroke is about 4 pixels wide."""
RULE = 90
"""A straight line this long is a printed rule. No pen stroke in a word is."""
RULED = 5_000
"""So many pixels of sharp printed rules show that the paper is in focus. A blurred page has none."""
EDGE = 30
DIRECTIONS = 24
PAIRS = DIRECTIONS**2
STEP = 5
"""Pixels along the edge between the two directions of a pair."""
MARGIN, HEAD, FOOT = 40, 0.12, 0.97
"""The scanner's border, the printed page number and the stamp are not handwriting."""
SMALL = 600
MIDDLE, SCALE = 128, 8
"""Turn a trait into one byte. Pages of one writer differ by about 1 in a trait, so by 8 steps."""
LEARNED = Path(__file__).with_name("hand_traits.npy")
"""The usual share of each pair and what it says about each trait. See data/handwriting."""
SMUDGE, SMUDGE_WIDTH = 4, 350
"""Writing darkens the paper around it by more than this, also where a blur hides every stroke."""
FEW_SMUDGES = 0.03
"""Empty paper has at most 0.017 of its area darkened, a blurred page of writing 0.07 or more."""
FULL = 99
"""Percentile of the ink that counts as black, so one blot does not make the writing pale."""

type Mask = NDArray[np.bool_]
type Shares = NDArray[np.float64]


def measure(page: Image.Image) -> tuple[str, Hand | None]:
    """The look and the hand of one page that was drawn PAGE_WIDTH wide.

    The look is a small copy of the ink alone, because all pages of a book share their rules and stamps.
    With little ink there is none, and the hand is None when the ink cannot be told from the paper.
    """
    grey = page.convert("L")
    ink, ruled = written_ink(grey)
    shares, edge = turns(ink)
    if edge >= LITTLE_INK:
        return _look(ink), Hand(_traits(shares), edge)
    return "", NOTHING if ruled >= RULED or _unmarked(grey) else None


def written_ink(grey: Image.Image) -> tuple[Mask, int]:
    """The ink without the printed rules, on the straightened page, and how much the rules were."""
    paper = int(np.median(np.asarray(grey)))
    ink = _ink(_written_part(grey.rotate(_skew(grey), Image.Resampling.BICUBIC, fillcolor=paper)))
    rules = _rules(ink)
    ruled = int(np.count_nonzero(ink & rules))
    ink &= ~rules
    ink &= ~_rules(ink.T).T
    return ink, ruled


def turns(ink: Mask) -> tuple[Shares, int]:
    """The root of how often each pair of directions follows each other on the edge, and how long that is."""
    smooth = _grey(ink).filter(ImageFilter.GaussianBlur(1.2))
    down, right = np.gradient(np.asarray(smooth, np.float32))  # Halves of whole numbers, so exact.
    edge = np.square(right) + np.square(down) > EDGE**2
    y, x = np.nonzero(edge)
    angle = np.mod(np.arctan2(down[edge], right[edge], dtype=float), 2 * np.pi)
    direction = np.zeros(edge.shape, np.intp)
    direction[edge] = np.minimum((angle / (2 * np.pi) * DIRECTIONS).astype(int), DIRECTIONS - 1)
    along = angle + np.pi / 2
    next_y = np.clip(np.rint(y + STEP * np.sin(along)).astype(int), 0, ink.shape[0] - 1)
    next_x = np.clip(np.rint(x + STEP * np.cos(along)).astype(int), 0, ink.shape[1] - 1)
    on = edge[next_y, next_x]
    pairs = direction[y, x][on] * DIRECTIONS + direction[next_y, next_x][on]
    return np.sqrt(np.bincount(pairs, minlength=PAIRS) / max(1, len(pairs))), len(y)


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
    """The turn that puts the ruled lines and the writing into level rows."""
    ink = _ink(grey.resize((SMALL, round(grey.height * SMALL / grey.width))))
    small = _grey(ink)

    def rows(angle: float) -> float:
        turned = np.asarray(small.rotate(angle))[40:-40, 60:-60]
        return float(np.square(np.diff(turned.sum(axis=1, dtype=np.int64))).sum())

    rough = max(range(-10, 11), key=rows)
    return max((rough + fifth / 5 for fifth in range(-4, 5)), key=rows)


def _rules(ink: Mask) -> Mask:
    """Everything that is part of a long line from left to right."""
    summed = np.cumsum(np.pad(ink, ((0, 0), (1, 0))), axis=1, dtype=np.int32)
    full = summed[:, RULE:] - summed[:, :-RULE] >= RULE * 0.85
    rule = np.zeros_like(ink)
    for along in range(0, RULE, 3):
        rule[:, along : along + full.shape[1]] |= full
    return rule
