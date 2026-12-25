from pathlib import Path

import pytest

from pagereader.adapters.case_files import load_cases, load_pins, save_pins
from pagereader.domain.answers import Question
from pagereader.domain.cases import Case, Source
from pagereader.domain.errors import CannotContinue
from pagereader.domain.handwriting import Hand
from pagereader.domain.pages import Pin, Region
from pagereader.domain.questions import NUMBER

RECORDED = Path(__file__).parents[2] / "data" / "page-numbers-2018"

LINE = (
    '{"id": "a", "group": "maths", "regions": [["maths", 1, [0, 0.26]], ["maths", 2, [0, 1]]], '
    '"question": "Which page?", "limit": 12, "truth": "7", "source": "read by Claude"}\n'
)


def test_a_case_is_read_from_its_line(tmp_path: Path) -> None:
    (tmp_path / "cases.jsonl").write_text(LINE)
    regions = (Region("maths", 1, (0, 0.26)), Region("maths", 2))
    assert load_cases(tmp_path) == [
        Case("a", "maths", regions, Question("Which page?", 12), "7", Source.LABEL)
    ]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (LINE + LINE, "line 2.*twice"),
        (LINE.replace("read by Claude", "a guess"), "line 1.*a guess"),
        (LINE.replace('"truth"', '"thruth"'), "line 1"),
        ("", "no cases"),
    ],
)
def test_a_faulty_label_file_is_refused(text: str, message: str, tmp_path: Path) -> None:
    (tmp_path / "cases.jsonl").write_text(text)
    with pytest.raises(CannotContinue, match=message):
        load_cases(tmp_path)


def test_a_set_without_cases_is_refused(tmp_path: Path) -> None:
    with pytest.raises(CannotContinue, match=r"cases\.jsonl is not there"):
        load_cases(tmp_path)


def test_the_recorded_cases_ask_what_the_book_check_asks() -> None:
    assert {case.question.text for case in load_cases(RECORDED)} == {NUMBER.text}


def test_pins_survive_saving(tmp_path: Path) -> None:
    assert load_pins(tmp_path) == {}
    pins = {"a": Pin("hash", "0f"), "b": Pin("whole page", "0f", Hand("00ff", 7))}
    save_pins(tmp_path, pins)
    assert "null" not in (tmp_path / "pictures.json").read_text(encoding="utf-8")
    assert load_pins(tmp_path) == pins
