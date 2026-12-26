"""Gets the answers a command needs, recorded or live, and shows the progress."""

import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import ExitStack, contextmanager
from datetime import timedelta
from functools import partial
from pathlib import Path
from typing import IO

from ..adapters.answers import AnswerFile, Recorded, Recording, open_to_record
from ..adapters.models import MODELS, open_model
from ..adapters.page_streams import PageShape
from ..adapters.tesseract import PageNumberOcr, check_version
from ..application.book_check import Asked, Round, ask_all
from ..application.readers import Reader
from ..domain.errors import CannotContinue
from .local import LOCAL, PICTURES

type Tell = Callable[[int, float], None]
type Follow = Callable[[Recorded, Asked], Tell]
"""Given the recording and what is missing in it. Gives what to call after each answer."""

IDENTITIES = {name: model.identity for name, model in MODELS.items()} | {
    "tesseract": PageNumberOcr.identity,
    "page-shape": PageShape.identity,
}


def recorded_readers(folder: Path) -> list[str]:
    """The readers with an answer file in a set."""
    names = sorted(file.stem for file in (folder / "answers").glob("*.jsonl"))
    if not names:
        raise CannotContinue(f"{folder} has no recorded answers. Add --live and a --reader.")
    if unknown := [name for name in names if name not in IDENTITIES]:
        raise CannotContinue(
            f"{folder / 'answers'} has answers by {', '.join(unknown)}, but the readers are "
            f"{', '.join(IDENTITIES)}. Move the other files out of that folder."
        )
    return names


def complete(
    name: str,
    rounds: Sequence[Round],
    folder: Path,
    live: bool,
    follow: Follow | None = None,
    messages: IO[str] | None = None,
) -> Recorded:
    """A recording with every answer the rounds want. When live, the missing ones are asked now.

    Without `follow` the progress is printed line by line, and without `messages` the model process writes
    where this program does.
    """
    place = folder / "answers" / f"{name}.jsonl"
    file = open_to_record(place) if live else AnswerFile(place)
    recorded = Recorded(IDENTITIES[name], file)
    with ExitStack() as opened:
        reader: Reader | None = None
        for wanted in (questions(recorded) for questions in rounds):
            missing = recorded.missing(wanted)
            if missing and not live:
                raise CannotContinue(
                    f"{len(missing)} of {len(wanted)} answers by {name} are missing from {place}. "
                    f"Add `--live --reader {name}` to record them. It asks only what is missing."
                )
            tell: Tell = partial(_tell, of=len(missing))
            if live and wanted and follow:
                tell = follow(recorded, missing)
            elif live and wanted:
                done = f"{len(wanted) - len(missing)} of {len(wanted)} answers"
                say(f"{done} by {name} are recorded in {place}.")
            if missing:
                _all_drawn(missing)
                reader = reader or opened.enter_context(_live(name, messages))
                ask_all(missing, Recording(reader, file), tell)
        if live and not reader and not follow:
            say("Nothing is left to ask. Move that file away to ask everything again.")
    return recorded


def _all_drawn(wanted: Asked) -> None:
    if absent := {picture for picture, _ in wanted if picture not in PICTURES}:
        raise CannotContinue(
            f"{len(absent)} pictures are not on this machine. Run `fetch` on this set first."
        )


@contextmanager
def _live(name: str, messages: IO[str] | None = None) -> Iterator[Reader]:
    if name == "tesseract":
        check_version()
        yield PageNumberOcr(PICTURES)
    elif name == "page-shape":
        yield PageShape(PICTURES)
    else:
        with open_model(MODELS[name], LOCAL / "models" / name, PICTURES, messages) as model:
            yield model


def _tell(done: int, seconds_left: float, of: int) -> None:
    if done % 10 == 0 or done == of:
        say(f"{done} of {of} asked, {timedelta(seconds=round(seconds_left))} left")


def say(text: str) -> None:
    print(text, file=sys.stderr, flush=True)
