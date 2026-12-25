"""The two ways of checking stand under their own names: only one of them sees that a page is blurred."""

import re
from collections.abc import Callable
from pathlib import Path

import pytest

from pagereader.adapters.answers import AnswerFile
from pagereader.adapters.case_files import save_pins
from pagereader.adapters.models import MODELS
from pagereader.adapters.scan_files import save_scans
from pagereader.application.book_check import questions
from pagereader.cli import main
from pagereader.domain.answers import Answer, Token
from pagereader.domain.books import Fault, Known, Scan, Sheet
from pagereader.domain.pages import Damage, Pin
from pagereader.domain.questions import KIND, NUMBER, READABLE

BOOK = tuple(Sheet("book", page) for page in range(1, 6))
BLURRED = (*BOOK[:2], Sheet("book", 3, Damage.BLURRED), *BOOK[3:])
SCANS = [
    Scan("book", "maths", BOOK),
    Scan("book-blurred", "maths", BLURRED, (Known(Fault.UNREADABLE, 3),)),
]


def test_each_way_of_checking_has_its_own_column(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pins_of: Callable[..., dict[str, Pin]],
) -> None:
    monkeypatch.chdir(tmp_path)
    pins = pins_of(*SCANS)
    save_scans(Path("books"), SCANS)
    save_pins(Path("books"), pins)
    file = AnswerFile(Path("books", "answers", "patram-4bit.jsonl"))
    blurred = [(pin.sha256, KIND) for key, pin in pins.items() if key.endswith("0-1 blurred")]
    for picture, question in [*questions(SCANS, pins), *blurred]:
        text = "No" if question == READABLE and "blurred" in picture else "Yes"
        if question == NUMBER:
            text = str(int(picture.removeprefix("book_")[0]) + 2)
        answer = Answer(text, (Token(text, 0.9),), seconds=1, stopped=True)
        file.save((MODELS["patram-4bit"].identity, picture, question), answer)
    assert main(["check", "books"]) == 0
    lines = [re.split(r"\s{2,}", line) for line in capsys.readouterr().out.splitlines()]
    cells = {line[0]: line[1:] for line in lines}
    assert cells["Checked by"] == ["all signals", "page numbers only"]
    caught = cells[f"Planted and caught: {Fault.UNREADABLE}"]
    assert [cell.split(",")[0] for cell in caught] == ["1 of 1", "0 of 1"]
