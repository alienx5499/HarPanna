import json
from hashlib import sha256
from pathlib import Path
from shutil import copytree

import pytest

from pagereader.adapters.case_files import load_pins
from pagereader.cli import main

RECORDED = Path(__file__).parents[1] / "data" / "page-numbers-2018"


@pytest.fixture(autouse=True)
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty working folder with a copy of the recorded set, like a fresh clone without pictures."""
    monkeypatch.chdir(tmp_path)
    copytree(RECORDED, tmp_path / "numbers")
    return tmp_path


def test_the_recorded_table_is_reproduced(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["evaluate", "numbers"]) == 0
    lines = [line.split()[:6] for line in capsys.readouterr().out.splitlines()]
    assert ["patram-4bit", "all", "60", "59", "1", "0"] in lines
    assert any(line[:3] == ["tesseract", "all", "60"] for line in lines)


def test_two_sets_that_show_the_same_view_pin_the_same_picture() -> None:
    numbers, books = load_pins(RECORDED), load_pins(RECORDED.with_name("books-2018"))
    shared = numbers.keys() & books.keys()
    assert len(shared) == 60
    assert [key for key in shared if numbers[key].sha256 != books[key].sha256] == []


def test_a_missing_answer_fails_the_run(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file = folder / "numbers" / "answers" / "patram-4bit.jsonl"
    file.write_text("\n".join(file.read_text().splitlines()[:-1]))
    assert main(["evaluate", "numbers"]) == 1
    assert "1 of 60 answers by patram-4bit are missing" in capsys.readouterr().err


def test_report_writes_the_page(folder: Path) -> None:
    assert main(["report", "numbers", "--reader", "patram-4bit", "--price-per-hour", "2"]) == 0
    html = (folder / "local" / "numbers.html").read_text()
    assert "12-043_chemistry-04" in html
    assert "patram-4bit: 1 not right" in html


def test_a_live_run_needs_the_model(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (folder / "numbers" / "answers" / "patram-official.jsonl").unlink(missing_ok=True)
    (folder / "local" / "pictures").mkdir(parents=True)
    for pin in load_pins(Path("numbers")).values():
        (folder / "local" / "pictures" / f"{pin.sha256}.png").touch()
    assert main(["evaluate", "numbers", "--live", "--reader", "patram-official"]) == 1
    assert "hf download" in capsys.readouterr().err


def test_fetch_draws_and_pins_every_case(folder: Path, documents: Path) -> None:
    set_folder = folder / "book"
    set_folder.mkdir()
    recorded = sha256((documents / "book.pdf").read_bytes()).hexdigest()
    (folder / "local").mkdir()
    documents.rename(folder / "local" / "documents")
    entry = {"book.pdf": {"url": "http://127.0.0.1:9/book.pdf", "sha256": recorded}}
    (set_folder / "documents.json").write_text(json.dumps(entry))
    case = {
        "id": "a", "group": "book", "regions": [["book", 1, [0, 1]]], "question": "Which page?",
        "limit": 12, "truth": "none", "source": "planted by a script",
    }  # fmt: skip
    (set_folder / "cases.jsonl").write_text(json.dumps(case))
    assert main(["fetch", "book"]) == 0
    pin = json.loads((set_folder / "pictures.json").read_text())["book/1 0-1"]["sha256"]
    assert (folder / "local" / "pictures" / f"{pin}.png").exists()
