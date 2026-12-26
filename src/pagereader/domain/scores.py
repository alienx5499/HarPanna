from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from math import sqrt
from statistics import quantiles
from typing import Self

from .cases import Verdict
from .errors import CannotContinue

Z = 1.959963984540054
"""Standard normal value for a 95% interval."""


@dataclass(frozen=True)
class Score:
    right: int
    wrong: int
    false_alarms: int

    @classmethod
    def of(cls, verdicts: Iterable[Verdict]) -> Self:
        count = Counter(verdicts)
        return cls(count[Verdict.RIGHT], count[Verdict.WRONG], count[Verdict.FALSE_ALARM])

    @property
    def total(self) -> int:
        return self.right + self.wrong + self.false_alarms

    @property
    def interval(self) -> tuple[float, float]:
        """95% Wilson score interval of the share that is right."""
        if not self.total:
            return 0.0, 1.0
        rate, spread = self.right / self.total, Z * Z / self.total
        middle = rate + spread / 2
        reach = sqrt(spread * (rate * (1 - rate) + spread / 4))
        return max(0.0, (middle - reach) / (1 + spread)), min(1.0, (middle + reach) / (1 + spread))


@dataclass(frozen=True)
class Speed:
    """Time to answer one question after another, never two at once."""

    pages: int
    seconds: tuple[float, ...]

    def __post_init__(self) -> None:
        if self.pages < 1 or sum(self.seconds) <= 0:
            raise CannotContinue("Speed needs at least one page and a measured time. Record it again.")

    @property
    def pages_per_minute(self) -> float:
        return 60 * self.pages / sum(self.seconds)

    def percentile(self, percent: int) -> float:
        return self._percentiles[percent - 1]

    @cached_property
    def _percentiles(self) -> list[float]:
        return quantiles(self.seconds, n=100, method="inclusive")

    def cost_per_1000_pages(self, price_per_hour: float) -> float:
        return 1000 * price_per_hour / (60 * self.pages_per_minute)
