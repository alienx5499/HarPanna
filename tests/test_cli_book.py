"""The `check-book` command on small PDFs that are really drawn. Only the model is a stand-in."""

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from pagereader.adapters.book_file import take_in
from pagereader.adapters.models import MODELS
from pagereader.adapters.pictures import Blank, draw
from pagereader.adapters.scan_files import save_scans
from pagereader.application.book_check import shown
from pagereader.application.new_book import scanned
from pagereader.cli import main
from pagereader.domain.answers import Answer, Question, Token
from pagereader.domain.pages import Region
from pagereader.domain.questions import CARRIES_ON, NUMBER, READABLE, STARTS_ANSWER

HALF = 0.4
"""Writing down to this share of a page leaves its lower half empty."""


class Truthful:
    """Knows what each picture shows, because it drew the same ones. `printed` is the number on each page."""

    identity = MODELS["patram-4bit"].identity

    def __init__(self, file: Path, printed: Sequence[int | None], patience: int = 1000) -> None:
        self.printed = printed
        self.patience = patience
        self.asked: list[tuple[str, Question]] = []
        self.shows: dict[str, tuple[Region, ...]] = {}
        for view in shown([scanned(file.stem, len(printed))]):
            try:
                self.shows[draw(view.regions, file.parent).sha256] = view.regions
            except Blank:
                continue

    def ask(self, picture: str, question: Question) -> Answer:
        if len(self.asked) == self.patience:
            raise KeyboardInterrupt
        self.asked.append((picture, question))
        numbers = [self.printed[region.page - 1] for region in self.shows[picture]]
        follows = None not in numbers and numbers[-1] == (numbers[0] or 0) + 1
        text = {
            NUMBER: str(numbers[0] or "none"),
            STARTS_ANSWER: "No",
            CARRIES_ON: "Yes" if follows else "No",
            READABLE: "Yes",
        }[question]
        return Answer(text, (Token(text, 0.9),), seconds=1, stopped=True)


@pytest.fixture(autouse=True)
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    return tmp_path


def scan_of(file: Path, *written: float) -> Path:
    """A PDF with lines of writing down to a share of each page. Every page has its own line height."""
    pages = []
    for number, share in enumerate(written, start=3):
        page = Image.new("RGB", (600, 400), "white")
        for top in range(10, round(400 * share), 6 * number):
            for word in range(40, 560, 40):  # unbroken lines would be the printed rules of empty paper
                ImageDraw.Draw(page).rectangle((word, top, word + 25, top + 3 * number), fill="black")
        pages.append(page)
    pages[0].save(file, "PDF", save_all=True, append_images=pages[1:])
    return file


def model(monkeypatch: pytest.MonkeyPatch, reader: Truthful) -> Truthful:
    @contextmanager
    def opened(*_: object) -> Iterator[Truthful]:
        yield reader

    monkeypatch.setattr("pagereader.cli.answering.open_model", opened)
    return reader


def test_a_whole_book_can_go_to_a_marker(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    file = scan_of(folder / "accounts.pdf", 1, 1, 1)
    model(monkeypatch, Truthful(file, [3, 4, 5]))
    assert main(["check-book", str(file)]) == 0
    line, screen = capsys.readouterr().out.splitlines()
    assert line == "This book can go to a marker."
    html = Path(screen).read_text()
    assert Path(screen).parent == Path("local")
    assert "<p>accounts</p>" in html
    assert "This book can go to a marker." in html
    assert "Names and roll numbers are not covered. Keep this file on this computer." in html
    assert "published PDF" not in html


def test_a_book_without_one_page_is_held_with_the_place_and_the_reason(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    file = scan_of(folder / "accounts.pdf", 1, 1, 1, 1)
    model(monkeypatch, Truthful(file, [3, 4, 6, 7]))
    assert main(["check-book", str(file)]) == 0
    line, screen = capsys.readouterr().out.splitlines()
    assert line == (
        "Hold this book. Place 3, page missing: "
        "The page number jumps from 4 to 6, so at least 1 page is missing."
    )
    assert "Hold this book. Check place 3." in Path(screen).read_text()


def test_a_new_book_is_asked_and_judged_exactly_like_a_book_of_the_evaluation(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file, printed = scan_of(folder / "accounts.pdf", 1, 1, 1, 1), [3, 4, 6, 7]
    new = model(monkeypatch, Truthful(file, printed))
    assert main(["check-book", str(file)]) == 0

    documents, books = folder / "local" / "documents", folder / "books"
    documents.mkdir()
    (documents / file.name).write_bytes(file.read_bytes())
    entry = {"url": "http://127.0.0.1:9/", "sha256": sha256(file.read_bytes()).hexdigest()}
    save_scans(books, [scanned("accounts", len(printed))])
    (books / "documents.json").write_text(json.dumps({file.name: entry}))
    (books / "masks.json").write_text('{"accounts": {}}')
    known = model(monkeypatch, Truthful(file, printed))
    assert main(["fetch", "books"]) == 0
    assert main(["check", "books", "--live", "--reader", "patram-4bit"]) == 0
    assert main(["show", "books", "accounts"]) == 0

    assert new.asked == known.asked
    (screen,) = (folder / "local").glob("accounts-*.html")
    of_new, of_known = screen.read_text(), (folder / "local" / "accounts.html").read_text()
    start, end = '<ul class="views">', "</ul>"
    assert of_new.partition(start)[2].partition(end)[0] == of_known.partition(start)[2].partition(end)[0]
    assert "data-found>" in of_new


def test_a_stopped_check_goes_on_where_it_was(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    file, command = scan_of(folder / "accounts.pdf", 1, 1, 1), ["check-book", "accounts.pdf"]
    first = model(monkeypatch, Truthful(file, [3, 4, 5], patience=4))
    assert main(command) == 1
    stopped = capsys.readouterr()
    assert stopped.out == ""
    assert "Stopped. Run the same command again to go on from here." in stopped.err

    second = model(monkeypatch, Truthful(file, [3, 4, 5]))
    assert main(command) == 0
    assert "4 of 6 answers by patram-4bit are recorded" in (told := capsys.readouterr().err)
    assert told.index("2 of 2 asked, 0:00:00 left") < told.index("1 of 1 asked, 0:00:00 left")
    assert (len(first.asked), len(second.asked)) == (4, 3)  # the join of page 2, and none for page 3
    assert not set(first.asked) & set(second.asked)


def test_empty_paper_does_not_hold_a_book(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The writing ends in the upper part of page 2, and the last two pages were never used."""
    file = scan_of(folder / "accounts.pdf", 1, HALF, 1, 0, 0)
    reader = model(monkeypatch, Truthful(file, [3, 4, 5, None, None]))
    assert main(["check-book", str(file)]) == 0
    line, screen = capsys.readouterr().out.splitlines()
    assert line == "This book can go to a marker. Nothing is written at place 4, 5."
    assert len(reader.asked) == 3 * 2 + 1
    html = Path(screen).read_text()
    assert html.count("data:image/webp;base64,") == 5
    assert "Looks the same as" not in html


def test_a_new_scan_under_an_old_name_starts_afresh(folder: Path) -> None:
    file = scan_of(folder / "scan.pdf", 1)
    (first, pages), (again, _) = take_in(file, folder / "books"), take_in(file, folder / "books")
    assert (first, pages) == (again, 1)
    second, pages = take_in(scan_of(file, 1, 1), folder / "books")
    assert second != first
    assert pages == 2
    assert (second / "scan.pdf").read_bytes() == file.read_bytes() != (first / "scan.pdf").read_bytes()


def test_the_ending_may_be_in_capitals(folder: Path) -> None:
    kept, _ = take_in(scan_of(folder / "SCAN01.PDF", 1), folder / "books")
    assert [each.name for each in kept.iterdir()] == ["SCAN01.pdf"]


LOCKED = b"""%%PDF-1.7
1 0 obj
<</Type/Catalog/Pages 2 0 R>>
endobj
2 0 obj
<</Type/Pages/Count 0/Kids[]>>
endobj
trailer
<</Root 1 0 R/ID[(a)(a)]/Encrypt<</Filter/Standard/V 1/R 2/P -4/O(%b)/U(%b)>>>>
%%%%EOF
""" % (b"o" * 32, b"u" * 32)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"a letter, not a scan", "book.pdf is empty, damaged or not a PDF"),
        (b"", "book.pdf is empty, damaged or not a PDF"),
        (LOCKED, "book.pdf is locked"),
        (None, "book.pdf is not a file on this computer"),
    ],
)
def test_a_file_that_cannot_be_checked_is_a_clear_error(
    folder: Path, capsys: pytest.CaptureFixture[str], content: bytes | None, message: str
) -> None:
    if content is not None:
        (folder / "book.pdf").write_bytes(content)
    assert main(["check-book", "book.pdf"]) == 1
    output = capsys.readouterr()
    assert output.err.startswith("error: ")
    assert message in output.err
    assert output.out == ""
    assert not (folder / "local").exists()


def test_a_scan_of_the_wrong_side_of_the_paper_is_an_error(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    scan_of(folder / "backs.pdf", 0, 0)
    assert main(["check-book", "backs.pdf"]) == 1
    output = capsys.readouterr()
    assert "There is nothing on any page of backs." in output.err
    assert output.out == ""
