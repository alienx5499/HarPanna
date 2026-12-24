from typing import Protocol

from ..domain.answers import Answer, Question


class Reader(Protocol):
    """Anything that answers a question about a picture: a model, plain OCR or a recording."""

    @property
    def identity(self) -> str:
        """What answered, exact enough that another version never passes for it."""

    def ask(self, picture: str, question: Question) -> Answer:
        """Answer from the picture with this pixel hash."""
