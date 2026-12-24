"""The public benchmark: does a page belong to the same document as the page before it."""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Self

from .answers import Question
from .cases import Case, Source, Verdict, judge
from .pages import Region
from .scores import Score

SAME_DOCUMENT = Question(
    "The picture shows two pages that came out of a scanner one after the other, with a red line between "
    "them. Does the page below the red line belong to the same document as the page above it? "
    "Answer yes or no.",
    limit=1,
)
"""Only the first word is asked for: the benchmark has two labels and no reasons."""
SAME, NEW = "yes", "no"


def pairs(streams: Mapping[str, Sequence[str]], lengths: Mapping[str, int]) -> list[Case]:
    """Every two pages that follow each other in a stream of documents.

    A page file is named as in the benchmark: the document, a dash, and the page counted from 0.
    """
    cases = []
    for stream, documents in streams.items():
        pages = [(document, page) for document in documents for page in range(lengths[document])]
        for place, (before, (document, page)) in enumerate(pairwise(pages), start=2):
            regions = tuple(Region(f"{name}-{number}", 1) for name, number in (before, (document, page)))
            group, truth = ("same document", SAME) if page else ("new document", NEW)
            cases.append(Case(f"{stream}-{place}", group, regions, SAME_DOCUMENT, truth, Source.PLANTED))
    return cases


@dataclass(frozen=True)
class Breaks:
    """How well the first pages of documents were found, counted as the benchmark counts them."""

    found: int
    missed: int
    invented: int

    @classmethod
    def of(cls, answers: Iterable[tuple[str, str]]) -> Self:
        """From what was said and what is true. As in the benchmark, only a clear "new" counts as one."""
        count = Counter((judge(said, NEW) is Verdict.RIGHT, truth == NEW) for said, truth in answers)
        return cls(count[True, True], count[False, True], count[True, False])

    @property
    def precision(self) -> float:
        return self.found / ((self.found + self.invented) or 1)

    @property
    def recall(self) -> float:
        return self.found / ((self.found + self.missed) or 1)

    @property
    def f1(self) -> float:
        return 2 * self.found / ((2 * self.found + self.missed + self.invented) or 1)

    @property
    def f1_interval(self) -> tuple[float, float]:
        """95% interval. F1 is 2s / (1 + s), where s is the share found of all first pages, true or said."""
        low, high = Score(self.found, self.missed + self.invented, 0).interval
        return 2 * low / (1 + low), 2 * high / (1 + high)
