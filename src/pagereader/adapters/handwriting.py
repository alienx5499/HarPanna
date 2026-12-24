"""Measures the shape of the ink on a page. Colour, paper and page layout play no part in it."""

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageFilter

from ..domain.handwriting import DIRECTIONS, LITTLE_INK, NOTHING, PAIRS, Hand
from ..domain.pages import PAGE_WIDTH

INK = 28
"""Ink is at least this much darker than the paper around it."""
PAPER = 25
"""Radius in pixels of what counts as around it. A pen stroke is about 4 pixels wide."""
RULE = 90
"""A straight line this long is a printed rule. No pen stroke in a word is."""
RULED = 5_000
"""So many pixels of sharp printed rules show that the paper is in focus. A blurred page has none."""
EDGE = 30
STEP = 5
"""Pixels along the edge between the two directions of a pair."""
MARGIN, HEAD, FOOT = 40, 0.12, 0.97
"""The scanner's border, the printed page number and the stamp are not handwriting."""
SMALL = 600
SCALE = 500
"""Turns the root of a share into one byte."""

type Mask = NDArray[np.bool_]


def measure(page: Image.Image) -> Hand | None:
    """The hand on one page that was drawn PAGE_WIDTH wide. None without any ink or rules."""
    grey = page.convert("L")
    paper = int(np.median(np.asarray(grey)))
    level = grey.rotate(_skew(grey), Image.Resampling.BICUBIC, fillcolor=paper)
    written = level.crop((MARGIN, int(level.height * HEAD), PAGE_WIDTH - MARGIN, int(level.height * FOOT)))
    ink = _ink(written)
    rules = _rules(ink)
    ruled = np.count_nonzero(ink & rules)
    ink &= ~rules
    ink &= ~_rules(ink.T).T
    hand = _turns(ink)
    return NOTHING if ruled >= RULED and (hand is None or hand.ink < LITTLE_INK) else hand


def _ink(grey: Image.Image) -> Mask:
    around = np.asarray(grey.filter(ImageFilter.BoxBlur(PAPER)), float)
    dark: Mask = np.asarray(grey, float) < around - INK
    return dark


def _skew(grey: Image.Image) -> float:
    """The turn that puts the ruled lines and the writing into level rows."""
    ink = _ink(grey.resize((SMALL, round(grey.height * SMALL / grey.width))))
    small = Image.fromarray(ink.astype(np.uint8) * 255)

    def rows(angle: float) -> float:
        turned = np.asarray(small.rotate(angle), float)[40:-40, 60:-60]
        return float(np.square(np.diff(turned.sum(axis=1))).sum())

    rough = max(range(-10, 11), key=rows)
    return max((rough + fifth / 5 for fifth in range(-4, 5)), key=rows)


def _rules(ink: Mask) -> Mask:
    """Everything that is part of a long line from left to right."""
    summed = np.cumsum(np.pad(ink, ((0, 0), (1, 0))), axis=1)
    full = summed[:, RULE:] - summed[:, :-RULE] >= RULE * 0.85
    rule = np.zeros_like(ink)
    for along in range(0, RULE, 3):
        rule[:, along : along + full.shape[1]] |= full
    return rule


def _turns(ink: Mask) -> Hand | None:
    smooth = Image.fromarray(ink.astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(1.2))
    down, right = np.gradient(np.asarray(smooth, float))
    edge = np.hypot(right, down) > EDGE
    y, x = np.nonzero(edge)
    if not len(y):
        return None
    angle = np.mod(np.arctan2(down, right), 2 * np.pi)
    direction = np.minimum((angle / (2 * np.pi) * DIRECTIONS).astype(int), DIRECTIONS - 1)
    along = angle[y, x] + np.pi / 2
    next_y = np.clip(np.rint(y + STEP * np.sin(along)).astype(int), 0, ink.shape[0] - 1)
    next_x = np.clip(np.rint(x + STEP * np.cos(along)).astype(int), 0, ink.shape[1] - 1)
    on = edge[next_y, next_x]
    pairs = direction[y, x][on] * DIRECTIONS + direction[next_y, next_x][on]
    shares = np.bincount(pairs, minlength=PAIRS) / max(1, len(pairs))
    turns = np.minimum(np.rint(np.sqrt(shares) * SCALE), 255).astype(np.uint8)
    return Hand(turns.tobytes().hex(), len(y))
