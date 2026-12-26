import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ..application.readers import Reader
from ..domain.answers import Answer, Question, Token
from ..domain.errors import CannotContinue
from .json_lines import read_each

type Key = tuple[str, str, Question]
"""Who answered, the hash of the picture, and the question with its settings."""


class AnswerFile:
    """Every recorded answer of one reader."""

    def __init__(self, file: Path) -> None:
        self.file = file
        self.answers: dict[Key, Answer] = {}
        if file.exists():
            read_each(file, self._add)

    def _add(self, entry: dict[str, Any]) -> None:
        key, answer = _parsed(entry)
        if self.answers.setdefault(key, answer) != answer:
            raise CannotContinue(
                "this question already has another answer higher up in the file. Remove one of them"
            )

    def save(self, key: Key, answer: Answer) -> None:
        self.answers[key] = answer
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with self.file.open("a", encoding="utf-8") as lines:
            lines.write(json.dumps(_entry(key, answer), ensure_ascii=False) + "\n")


def open_to_record(file: Path) -> AnswerFile:
    """A run that died while writing leaves half a line. It is cut off, so that question is asked again."""
    if file.exists():
        content = file.read_bytes()
        last = content.rfind(b"\n") + 1
        with file.open("r+b") as lines:
            if _is_whole(content[last:]):  # only its line break is gone, as some editors leave it
                lines.seek(len(content))
                lines.write(b"\n")
            else:
                lines.truncate(last)
    return AnswerFile(file)


def _is_whole(line: bytes) -> bool:
    try:
        json.loads(line)
    except ValueError:
        return False
    return True


class Recorded:
    """Replays a reader from its file. It never loads a model and never guesses."""

    def __init__(self, identity: str, file: AnswerFile) -> None:
        self.identity = identity
        self._file = file

    def missing(self, wanted: Iterable[tuple[str, Question]]) -> list[tuple[str, Question]]:
        """The pictures and questions that have no answer yet."""
        return [each for each in wanted if (self.identity, *each) not in self._file.answers]

    def ask(self, picture: str, question: Question) -> Answer:
        try:
            return self._file.answers[self.identity, picture, question]
        except KeyError:
            raise CannotContinue(
                f"{self._file.file} has no answer by {self.identity} for picture {picture[:12]} and "
                f"{question}. Record it with --live."
            ) from None


class Recording:
    """Asks a live reader what is not recorded yet, and keeps what it says."""

    def __init__(self, reader: Reader, file: AnswerFile) -> None:
        self.identity = reader.identity
        self._reader = reader
        self._file = file

    def ask(self, picture: str, question: Question) -> Answer:
        key = (self.identity, picture, question)
        if key not in self._file.answers:
            self._file.save(key, self._reader.ask(picture, question))
        return self._file.answers[key]


def _entry(key: Key, answer: Answer) -> dict[str, Any]:
    reader, picture, question = key
    return {
        "reader": reader,
        "picture": picture,
        "question": question.text,
        "limit": question.limit,
        **({"given": question.given} if question.given else {}),
        "text": answer.text,
        "tokens": answer.tokens,
        "seconds": answer.seconds,
        "stopped": answer.stopped,
    }


def _parsed(entry: dict[str, Any]) -> tuple[Key, Answer]:
    question = Question(entry["question"], entry["limit"], entry.get("given"))
    tokens = tuple(Token(text, probability) for text, probability in entry["tokens"])
    answer = Answer(entry["text"], tokens, entry["seconds"], entry["stopped"])
    return (entry["reader"], entry["picture"], question), answer
