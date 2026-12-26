from collections.abc import Callable
from pathlib import Path

import pytest

from pagereader.adapters.answers import Recorded, Recording, open_to_record
from pagereader.adapters.terminal import watching
from pagereader.adapters.terminal.watching import Progress, Watcher
from pagereader.application.book_check import Asked, Seen, ask_all, questions
from pagereader.domain.answers import Question
from pagereader.domain.questions import NUMBER
from tests.adapters.terminal.on_screen import scan_of
from tests.stand_ins import StandIn, pins_of

SCAN = scan_of(3)
PINS = pins_of(SCAN)


@pytest.fixture
def seconds(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The clock. It stands still until a test moves it."""
    now = [0.0]
    monkeypatch.setattr(watching, "monotonic", lambda: now[0])
    return now


class Reading:
    """A check of three pages, two questions each, that is followed."""

    def __init__(
        self, folder: Path, told: list[Progress], has_left: Callable[[], bool] = lambda: False
    ) -> None:
        self.model = StandIn(lambda _, question: "7" if question == NUMBER else "Yes")
        self.file = open_to_record(folder / "answers.jsonl")
        self.recorded = Recorded(self.model.identity, self.file)
        self.watcher = Watcher(SCAN, told.append, has_left)

    def ask(self, wanted: Asked, each: Callable[[], None] = lambda: None) -> None:
        missing = self.recorded.missing(wanted)
        tell = self.watcher.follow(PINS, self.recorded, missing)

        def answered(done: int, left: float) -> None:
            each()
            tell(done, left)

        ask_all(missing, Recording(self.model, self.file), answered)


def test_the_screens_hear_of_every_step(tmp_path: Path) -> None:
    told: list[Progress] = []
    Reading(tmp_path, told).ask(questions([SCAN], PINS))
    assert [each.doing for each in told] == [
        "Drawing the pages",
        "Loading the model",
        "Reading page 1",
        "Reading page 2",
        "Reading page 2",
        "Reading page 3",
        "Reading page 3",
        "Comparing the pages",
    ]
    assert [(each.done, each.of) for each in told] == [(0, 0), *((done, 6) for done in range(7))]
    assert told[0].pages == [Seen(1, None, True), Seen(2, None, True), Seen(3, None, True)]
    assert told[-1].pages == [Seen(1, 7, False), Seen(2, 7, False), Seen(3, 7, False)]


def test_the_time_that_is_left_does_not_count_the_loading(tmp_path: Path, seconds: list[float]) -> None:
    told: list[Progress] = []

    def later() -> None:
        seconds[0] += 100 if seconds[0] == 0 else 6

    Reading(tmp_path, told).ask(questions([SCAN], PINS), later)
    paces = [each.pace for each in told]
    assert paces[:5] == [()] * 5
    assert paces[5:] == [("about 10 s left", "5 pages a minute"), ("about 10 s left", "5 pages a minute"), ()]


@pytest.mark.parametrize(
    ("seconds_left", "said"),
    [(1, "about 10 s left"), (44, "about 40 s left"), (94, "about 90 s left"), (125, "about 2 min left")],
)
def test_the_time_that_is_left_is_round(seconds_left: float, said: str) -> None:
    assert watching._about(seconds_left) == said


def test_the_second_round_looks_again_and_a_recorded_one_only_compares(tmp_path: Path) -> None:
    told: list[Progress] = []
    reading, wanted = Reading(tmp_path, told), questions([SCAN], PINS)
    reading.ask(wanted)
    told.clear()
    reading.ask(wanted)
    assert [each.doing for each in told] == ["Comparing the pages"]
    told.clear()
    again: Asked = [(picture, Question("Is anything on it?", 4)) for picture, _ in wanted[:1]]
    reading.ask(again)
    assert told[-1].done == 1


def test_who_has_left_ends_the_check_after_the_answer_which_is_kept(tmp_path: Path) -> None:
    told: list[Progress] = []
    reading = Reading(tmp_path, told, lambda: len(told) == 4)
    wanted = questions([SCAN], PINS)
    with pytest.raises(KeyboardInterrupt):
        reading.ask(wanted)
    assert len(reading.model.asked) == 3
    assert len(reading.recorded.missing(wanted)) == 3
