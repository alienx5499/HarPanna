from dataclasses import dataclass
from math import prod
from typing import NamedTuple

from .errors import CannotContinue


@dataclass(frozen=True)
class Question:
    """A question about one picture. With `given`, the reader only says how likely that answer is."""

    text: str
    limit: int
    given: str | None = None

    def __post_init__(self) -> None:
        if self.limit < 1 or self.given == "":
            raise CannotContinue(
                f"{self} allows no answer. Use a limit above 0 and a given answer with text."
            )


class Token(NamedTuple):
    text: str
    probability: float


@dataclass(frozen=True)
class Answer:
    text: str
    tokens: tuple[Token, ...]
    seconds: float
    stopped: bool
    """True when the reader ended the answer itself, False when it ran into the limit."""

    @property
    def probability(self) -> float | None:
        """How likely the whole text is. None when the reader gave no tokens."""
        return prod(token.probability for token in self.tokens) if self.tokens else None
