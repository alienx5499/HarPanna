from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cache, lru_cache
from math import acos, cos, pi, sqrt, sumprod
from operator import itemgetter

from .errors import CannotContinue
from .handwriting import Hand

PAGE_WIDTH = 1200
"""Every page is drawn this many pixels wide, so the same writing has the same size on every scan."""
LOOK_WIDTH, LOOK_HEIGHT = 32, 44
"""Small enough that the writing blurs away and the layout of a page stays."""
IN_FOCUS = 30
"""The steepest steps on 2,313 published pages are 33 grey levels or more. On blurred pages they are 27 at
most, also where every word can still be read. Empty paper has none."""
DIGITS = b"0123456789abcdef"
"""One for each grey of a look."""
GREYS = bytes.maketrans(DIGITS, bytes(range(len(DIGITS))))
ROUNDING = 1e-9
"""Much larger than any rounding error in these sums."""


class Damage(StrEnum):
    """What a script does to a good page to make a known bad one."""

    BLURRED = "blurred"
    TURNED = "turned"


@dataclass(frozen=True)
class Document:
    name: str
    url: str
    sha256: str
    turns: tuple[int, ...] = ()
    """Degrees clockwise for each page, for a document that was published lying on its side."""


@dataclass(frozen=True)
class Region:
    """A band across a page. The band is its top and bottom edge, as shares of the page height."""

    document: str
    page: int
    band: tuple[float, float] = (0, 1)
    damage: Damage | None = None
    from_below: bool = False
    """Seen by someone who holds the page the other way round, so the band starts at the lower edge."""

    def __post_init__(self) -> None:
        top, bottom = self.band
        if self.page < 1 or not 0 <= top < bottom <= 1:
            raise CannotContinue(f"{self} is not on a page. Pages start at 1 and a band lies within 0 to 1.")


def picture_key(regions: Sequence[Region]) -> str:
    """Names a picture by what it shows, so the same view of a page is drawn and asked about only once."""
    return _key(tuple(regions))


@cache
def _key(regions: tuple[Region, ...]) -> str:
    return " + ".join(
        " ".join(
            [
                f"{r.document}/{r.page}",
                f"{r.band[0]:.15g}-{r.band[1]:.15g}",
                *([r.damage] if r.damage else []),
                *(["from below"] if r.from_below else []),
            ]
        )
        for r in regions
    )


@dataclass(frozen=True)
class Pin:
    """What is recorded of a picture, so answers and repeated pages are found without the picture itself."""

    sha256: str
    look: str = ""
    """A small copy of the ink: one hex digit per pixel, row by row. Only for a whole page with writing."""
    hand: Hand | None = None
    """Only for a whole page."""
    steepest: int | None = None
    """How much the grey changes from one pixel to the next at a sharp edge. Only for a whole page."""

    @property
    def empty(self) -> bool:
        """Little or nothing is written on the page."""
        return self.hand is not None and self.hand.empty

    @property
    def sharp(self) -> bool:
        return self.steepest is not None and self.steepest >= IN_FOCUS


@dataclass(frozen=True)
class Picture:
    """A drawn picture, named by the hash of its pixels so the file format does not matter."""

    sha256: str
    png: bytes
    look: str
    hand: Hand | None = None
    steepest: int | None = None

    @property
    def pin(self) -> Pin:
        return Pin(self.sha256, self.look, self.hand, self.steepest)


def likeness(look: str, other: str, least: float = -1) -> float:
    """How alike two pictures are, from -1 to 1. A repeated page stays near 1 when it was scanned twice.

    For two that are less alike than `least` it is some value below that, which is found much faster.
    """
    if look == other:
        return 1.0
    # Sorted, so the order of the two does not change the result.
    fixed, moved = sorted((look, other))
    (middle, _), (unshifted, reach) = _middle(fixed), _middle(moved)
    unmoved = sumprod(middle, unshifted)
    # Angles add up at most: a shift brings the two no closer than it moves one away from itself.
    if unmoved < cos(min(pi, acos(least) + reach)) - ROUNDING:
        return unmoved
    return max(sumprod(middle, window) for window in _windows(moved))


@cache  # small, and needed for every pair of pages, so none is dropped however long the book is
def _middle(look: str) -> tuple[tuple[float, ...], float]:
    """A look without its edge, and the largest angle between it and a shift, each taken as a direction."""
    windows = _windows(look)
    middle = windows[len(windows) // 2]
    return middle, acos(min(1, *(sumprod(middle, window) for window in windows)))


@lru_cache(maxsize=512)  # nine times as large, and needed only for pages that are nearly alike
def _windows(look: str) -> list[tuple[float, ...]]:
    """A look without its edge, once for every shift by one pixel, with the unmoved one in the middle."""
    if len(look) != LOOK_WIDTH * LOOK_HEIGHT:
        raise CannotContinue(
            f"A look has {len(look)} pixels, not {LOOK_WIDTH} x {LOOK_HEIGHT}. Pin it again."
        )
    greys = look.encode().translate(GREYS)
    rows = [greys[i : i + LOOK_WIDTH] for i in range(0, len(greys), LOOK_WIDTH)]
    return [
        _standard(b"".join([row[left : left - 2 or None] for row in rows[down : LOOK_HEIGHT - 2 + down]]))
        for down in range(3)
        for left in range(3)
    ]


def _standard(greys: bytes) -> tuple[float, ...]:
    """Mean 0 and length 1, so that a darker or paler scan makes no difference."""
    mean = sum(greys) / len(greys)
    away = [grey - mean for grey in range(len(DIGITS))]
    in_place = itemgetter(*greys)  # there are few greys, so each is worked out once
    length = sqrt(sum(in_place([each**2 for each in away])))
    window: tuple[float, ...] = in_place([each / (length or 1) for each in away])
    return window
