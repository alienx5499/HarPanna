"""What several tests share: a stand-in for the model, its answers, and pages that differ in their layout."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

import pytest

from pagereader.adapters.models import MODELS
from pagereader.application.book_check import shown
from pagereader.domain.answers import Answer, Question, Token
from pagereader.domain.books import Scan
from pagereader.domain.pages import LOOK_HEIGHT, LOOK_WIDTH, Pin, picture_key


def answer(text: str, sure: float = 0.9) -> Answer:
    return Answer(text, (Token(text, sure),), seconds=1, stopped=True)


class StandIn:
    """Stands in for the model. `says` gives the text of an answer. After `patience` answers it is stopped."""

    identity = MODELS["patram-4bit"].identity

    def __init__(self, says: Callable[[str, Question], str], patience: int = 1000) -> None:
        self.says = says
        self.patience = patience
        self.asked: list[tuple[str, Question]] = []

    def ask(self, picture: str, question: Question) -> Answer:
        if len(self.asked) == self.patience:
            raise KeyboardInterrupt
        self.asked.append((picture, question))
        return answer(self.says(picture, question))


def put_in_place(monkeypatch: pytest.MonkeyPatch, model: StandIn) -> StandIn:
    """Puts it where the command line would load the real model."""

    @contextmanager
    def opened(*_: object) -> Iterator[StandIn]:
        yield model

    monkeypatch.setattr("pagereader.cli.answering.open_model", opened)
    return model


def look(first: int = 0, every: int = 5) -> str:
    """Dark lines on light paper, as a page with a line of writing in every fifth row."""
    return "".join(("1" if row % every == first else "e") * LOOK_WIDTH for row in range(LOOK_HEIGHT))


def look_of(page: int) -> str:
    """Pages differ in how far apart their lines are."""
    return look(every=page + 3)


def pins_of(*scans: Scan) -> dict[str, Pin]:
    """Pins the pictures of some scans. Each is named by what it shows, so a stand-in can read the name."""
    views = {picture_key(view.regions): view for view in shown(scans)}
    return {key: Pin(key.replace("/", "_"), look_of(view.regions[-1].page)) for key, view in views.items()}
