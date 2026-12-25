from dataclasses import replace
from pathlib import Path

import pytest

from pagereader.adapters.answers import AnswerFile, Recorded, Recording, open_to_record
from pagereader.domain.answers import Answer, Question, Token
from pagereader.domain.errors import CannotContinue

QUESTION = Question("Which page?", 9)
ANSWER = Answer("पृष्ठ ७", (Token("पृष्ठ", 0.9), Token(" ७", 0.8)), seconds=0.7, stopped=True)


class Live:
    identity = "model@1"

    def __init__(self) -> None:
        self.asked: list[str] = []

    def ask(self, picture: str, question: Question) -> Answer:
        self.asked.append(picture)
        return replace(ANSWER, text=f"{ANSWER.text} {picture}")


def test_a_recorded_answer_replays_the_same(tmp_path: Path) -> None:
    file = tmp_path / "answers" / "model.jsonl"
    live = Recording(Live(), AnswerFile(file))
    said = [live.ask(picture, QUESTION) for picture in ("one", "two")]
    replayed = Recorded("model@1", AnswerFile(file))
    assert [replayed.ask(picture, QUESTION) for picture in ("one", "two")] == said
    assert said[0] != said[1]


@pytest.mark.parametrize(
    ("reader", "picture", "question"),
    [
        ("model@2", "picture", QUESTION),
        ("model@1", "another", QUESTION),
        ("model@1", "picture", Question("Which book?", 9)),
        ("model@1", "picture", Question("Which page?", 13)),
        ("model@1", "picture", Question("Which page?", 9, given="7")),
    ],
)
def test_a_missing_answer_is_a_loud_error(
    reader: str, picture: str, question: Question, tmp_path: Path
) -> None:
    file = tmp_path / "model.jsonl"
    Recording(Live(), AnswerFile(file)).ask("picture", QUESTION)
    with pytest.raises(CannotContinue, match="--live"):
        Recorded(reader, AnswerFile(file)).ask(picture, question)


def test_a_recorded_question_is_not_asked_again(tmp_path: Path) -> None:
    file = tmp_path / "model.jsonl"
    live = Live()
    for _ in range(2):
        assert Recording(live, AnswerFile(file)).ask("picture", QUESTION).text == "पृष्ठ ७ picture"
    assert live.asked == ["picture"]
    assert len(file.read_text().splitlines()) == 1


def test_a_new_answer_is_added_without_touching_the_others(tmp_path: Path) -> None:
    file = tmp_path / "model.jsonl"
    Recording(Live(), AnswerFile(file)).ask("one", QUESTION)
    before = file.read_text().replace("0.7", "0.70")
    file.write_text(before)
    Recording(Live(), AnswerFile(file)).ask("two", QUESTION)
    first, second = file.read_text().splitlines(keepends=True)
    assert first == before
    assert '"picture": "two"' in second


def test_half_a_line_from_a_stopped_run_is_asked_again(tmp_path: Path) -> None:
    file = tmp_path / "model.jsonl"
    live = Recording(Live(), open_to_record(file))
    for picture in ("one", "two"):
        live.ask(picture, QUESTION)
    file.write_bytes(file.read_bytes()[:-20])
    with pytest.raises(CannotContinue, match="line 2"):
        AnswerFile(file)
    assert [picture for _, picture, _ in open_to_record(file).answers] == ["one"]
    Recording(Live(), open_to_record(file)).ask("two", QUESTION)
    assert len(AnswerFile(file).answers) == 2


def test_a_whole_last_line_without_its_line_break_is_kept(tmp_path: Path) -> None:
    file = tmp_path / "model.jsonl"
    live = Recording(Live(), open_to_record(file))
    for picture in ("one", "two"):
        live.ask(picture, QUESTION)
    before = file.read_bytes()
    file.write_bytes(before[:-1])
    recorded = open_to_record(file)
    assert [picture for _, picture, _ in recorded.answers] == ["one", "two"]
    Recording(Live(), recorded).ask("three", QUESTION)
    assert file.read_bytes().startswith(before)
    assert len(AnswerFile(file).answers) == 3


@pytest.mark.parametrize("odd", ["\u2028", "\u2029", "\x85", "\x0c", "\r", "\n"])
def test_a_line_break_inside_an_answer_does_not_split_its_line(odd: str, tmp_path: Path) -> None:
    file = tmp_path / "model.jsonl"
    key = ("model@1", "one", QUESTION)
    AnswerFile(file).save(key, replace(ANSWER, text=f"7{odd}8"))
    AnswerFile(file).save(("model@1", "two", QUESTION), ANSWER)
    assert AnswerFile(file).answers[key].text == f"7{odd}8"


def test_two_different_answers_to_one_question_are_refused(tmp_path: Path) -> None:
    file = tmp_path / "model.jsonl"
    key = ("model@1", "one", QUESTION)
    for _ in range(2):
        AnswerFile(file).save(key, ANSWER)
    assert AnswerFile(file).answers == {key: ANSWER}
    AnswerFile(file).save(key, replace(ANSWER, text="8"))
    with pytest.raises(CannotContinue, match=r"line 3 .*another answer"):
        AnswerFile(file)


def test_a_damaged_recording_names_its_line(tmp_path: Path) -> None:
    file = tmp_path / "model.jsonl"
    file.write_text('{"picture": "p"}\n')
    with pytest.raises(CannotContinue, match=r"model\.jsonl line 1"):
        AnswerFile(file)
