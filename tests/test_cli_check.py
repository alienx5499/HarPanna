"""The `check` command on a made-up book of six pages, and the same book without its fourth page."""

import re
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from shutil import copy

import pytest
from PIL import Image

from pagereader.adapters.answers import AnswerFile, Recording
from pagereader.adapters.case_files import load_pins, save_pins
from pagereader.adapters.scan_files import save_scans
from pagereader.application.book_check import ask_all, questions
from pagereader.cli import main
from pagereader.domain.answers import Question
from pagereader.domain.books import Fault, Known, Scan, Sheet
from pagereader.domain.pages import Damage, Pin
from pagereader.domain.questions import KIND, NUMBER, READABLE
from tests.stand_ins import StandIn, pins_of, put_in_place

BOOK = tuple(Sheet("book", page) for page in range(1, 7))
SCANS = [
    Scan("book", "maths", BOOK),
    Scan("book-missing", "maths", BOOK[:3] + BOOK[4:], (Known(Fault.MISSING, 4),)),
]
TURNED = Scan(
    "turned",
    "maths",
    (*BOOK[:3], replace(BOOK[3], damage=Damage.TURNED), *BOOK[4:]),
    (Known(Fault.UNREADABLE, 4),),
)
NEEDED = 6 * 2
"""The number of each page and whether it can be read."""


def truth(picture: str, question: Question) -> str:
    """Pictures are named by what they show, so the answer is in the name."""
    if question == NUMBER:
        return str(int(re.findall(r"book_(\d)", picture)[0]) + 2)
    if question == KIND:
        return "writing"
    return "No" if Damage.TURNED in picture else "Yes"


@pytest.fixture(autouse=True)
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty working folder with a set of scans and its pins, but no picture, document or model."""
    monkeypatch.chdir(tmp_path)
    prepare_set(tmp_path / "books", SCANS)
    return tmp_path


def prepare_set(folder: Path, scans: Sequence[Scan]) -> None:
    save_scans(folder, scans)
    save_pins(folder, pins_of(*scans))


@pytest.fixture
def answers(folder: Path) -> Path:
    file = folder / "books" / "answers" / "patram-4bit.jsonl"
    wanted = questions(SCANS, load_pins(folder / "books"))
    ask_all(wanted, Recording(StandIn(truth), AnswerFile(file)), lambda *_: None)
    return file


def live_model(monkeypatch: pytest.MonkeyPatch, patience: int = 1000) -> StandIn:
    """Puts every picture on this machine and the stand-in where the real model would be."""
    pictures = Path("local/pictures")
    pictures.mkdir(parents=True, exist_ok=True)
    for pin in load_pins(Path("books")).values():
        (pictures / f"{pin.sha256}.png").touch()
    return put_in_place(monkeypatch, StandIn(truth, patience))


def test_the_table_comes_from_the_recorded_answers_alone(
    answers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["check", "books"]) == 0
    lines = {line.split("  ")[0]: line for line in capsys.readouterr().out.splitlines()}
    assert lines["Planted and caught: page missing"].count("1 of 1") == 2
    assert "none in this set" in lines["Real faults caught"]
    assert lines["Good books wrongly flagged"].count("0 of 1") == 2
    assert lines["Pages flagged in good books"].count("0 of 6, 0.0 per 100") == 2


def test_the_two_ways_of_checking_stand_in_their_own_columns(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A page upside down has its right number here, so the numbers alone cannot show it."""
    prepare_set(folder / "books", [SCANS[0], TURNED])
    live_model(monkeypatch)
    assert main(["check", "books", "--live", "--reader", "patram-4bit"]) == 0
    lines = [re.split(r"  +", line) for line in capsys.readouterr().out.splitlines()]
    assert ["Checked by", "all signals", "page numbers only"] in lines
    (caught,) = (line for line in lines if line[0] == "Planted and caught: page unreadable")
    assert [cell[:6] for cell in caught[1:]] == ["1 of 1", "0 of 1"]


def test_missing_answers_are_counted_and_fail_the_run(
    answers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lines = answers.read_text().splitlines(keepends=True)
    answers.write_text("".join(lines[2:]))
    assert main(["check", "books"]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert f"2 of {NEEDED} answers by patram-4bit are missing" in output.err
    assert "Add `--live --reader patram-4bit`" in output.err


def test_a_set_without_answers_fails_the_run(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", "books"]) == 1
    assert "no recorded answers" in capsys.readouterr().err


def test_a_file_in_the_answers_that_is_not_from_a_reader_is_named(
    answers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    copy(answers, answers.with_name("patram-4bit-old.jsonl"))
    assert main(["check", "books"]) == 1
    error = capsys.readouterr().err
    assert "has answers by patram-4bit-old, but the readers are patram-4bit, " in error
    assert "Move the other files out of that folder." in error


@pytest.mark.parametrize(
    ("command", "file"),
    [
        (["check", "nowhere"], "nowhere/scans.jsonl"),
        (["show", "nowhere", "book"], "nowhere/scans.jsonl"),
        (["evaluate", "books"], "books/cases.jsonl"),
        (["report", "books"], "books/cases.jsonl"),
        (["fetch", "nowhere"], "nowhere/documents.json"),
        (["plant", "nowhere", "--seed", "1"], "nowhere/pages.json"),
    ],
)
def test_a_wrong_folder_is_a_clear_error(
    capsys: pytest.CaptureFixture[str], command: list[str], file: str
) -> None:
    assert main(command) == 1
    assert capsys.readouterr().err.startswith(f"error: {file} is not there. Check the folder")


def test_a_stopped_live_run_continues_where_it_was(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    command = ["check", "books", "--live", "--reader", "patram-4bit"]
    first = live_model(monkeypatch, patience=9)
    with pytest.raises(KeyboardInterrupt):
        main(command)
    second = live_model(monkeypatch)
    assert main(command) == 0
    assert (len(first.asked), len(second.asked)) == (9, NEEDED - 9)
    assert len({*first.asked, *second.asked}) == NEEDED
    told = capsys.readouterr()
    assert f"9 of {NEEDED} answers by patram-4bit are recorded in" in told.err
    assert "3 of 3 asked, 0:00:00 left" in told.err

    third = live_model(monkeypatch)
    assert main(command) == 0
    assert not third.asked
    output = capsys.readouterr()
    assert "Nothing is left to ask" in output.err
    assert output.out == told.out


def test_a_doubt_is_asked_about_in_the_same_run(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    prepare_set(folder / "books", [SCANS[0], TURNED])
    model = live_model(monkeypatch)
    assert main(["check", "books", "--live", "--reader", "patram-4bit"]) == 0
    assert [question for _, question in model.asked[NEEDED:]] == [NUMBER, READABLE, KIND]
    assert main(["check", "books"]) == 0


def test_a_live_run_without_the_pictures_does_not_start(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", "books", "--live", "--reader", "patram-4bit"]) == 1
    assert f"{NEEDED} pictures are not on this machine. Run `fetch`" in capsys.readouterr().err


def fetched(folder: Path, documents: Path, page: int) -> dict[str, Pin]:
    """The pins after `fetch` on a scan of this one page."""
    (folder / "local").mkdir()
    documents.rename(folder / "local" / "documents")
    (folder / "books" / "documents.json").write_text("{}")
    save_scans(folder / "books", [Scan("book", "maths", (Sheet("book", page),))])
    save_pins(folder / "books", {})
    assert main(["fetch", "books"]) == 0
    return load_pins(folder / "books")


def test_fetch_draws_every_view_of_the_scans(folder: Path, documents: Path) -> None:
    assert list(fetched(folder, documents, 1)) == ["book/1 0-0.26", "book/1 0-1", "book/1 0-0.26 from below"]
    # Nothing is written at the lower edge of this page.
    assert len(list((folder / "local" / "pictures").iterdir())) == 2


def test_fetch_takes_an_empty_page_of_a_book_as_it_is(folder: Path, documents: Path) -> None:
    """Page 2 of the book has nothing on it."""
    pins = fetched(folder, documents, 2)
    assert len(pins) == 3
    assert all(pin.empty for pin in pins.values())


def test_show_writes_the_screen_of_one_scan(
    folder: Path, answers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    documents = folder / "local" / "documents"
    documents.mkdir(parents=True)
    pages = [Image.linear_gradient("L").resize((600, 400)) for _ in BOOK]
    pages[0].save(documents / "book.pdf", save_all=True, append_images=pages[1:])
    (folder / "books" / "masks.json").write_text('{"book": {}}')
    assert main(["show", "books", "book-missing"]) == 0
    assert Fault.MISSING.shown in (folder / "local" / "book-missing.html").read_text()

    (folder / "books" / "masks.json").write_text("{}")
    assert main(["show", "books", "book"]) == 1
    assert "Nobody has looked for names in book" in capsys.readouterr().err
    assert not (folder / "local" / "book.html").exists()


def test_show_refuses_an_unknown_scan(answers: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["show", "books", "nobody"]) == 1
    assert "has no scan nobody" in capsys.readouterr().err


def test_plant_makes_the_recorded_scans_again(folder: Path) -> None:
    recorded = Path(__file__).parents[1] / "data" / "books-2018"
    copy(recorded / "pages.json", folder / "books")
    assert main(["plant", "books", "--seed", "2018"]) == 0
    made = (folder / "books" / "scans.jsonl").read_text()
    assert made == (recorded / "scans.jsonl").read_text()
