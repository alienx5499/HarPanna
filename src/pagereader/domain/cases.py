from dataclasses import dataclass
from enum import StrEnum

from .answers import Question
from .pages import Region

NOTHING = "none"
"""The answer that says there is nothing to read."""


class Source(StrEnum):
    """Where the truth of a case came from."""

    PLANTED = "planted by a script"
    EYE = "read by eye"
    TEXT_LAYER = "text layer"


class Verdict(StrEnum):
    RIGHT = "right"
    WRONG = "wrong"
    FALSE_ALARM = "false alarm"


@dataclass(frozen=True)
class Case:
    """A question with a known answer. Two regions are shown as one joined picture."""

    id: str
    group: str
    regions: tuple[Region, ...]
    question: Question
    truth: str
    source: Source


def judge(answer: str, truth: str) -> Verdict:
    said, true = _plain(answer), _plain(truth)
    if said == true:
        return Verdict.RIGHT
    return Verdict.FALSE_ALARM if said and true == NOTHING else Verdict.WRONG


def _plain(text: str) -> str:
    return text.strip().rstrip(".").casefold()
