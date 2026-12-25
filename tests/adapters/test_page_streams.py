import sys
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image, ImageChops

from pagereader.adapters.case_files import load_cases, load_pins
from pagereader.adapters.page_streams import PageShape, breaks_as_text, keep_page, unpack
from pagereader.adapters.pictures import PictureFolder, draw
from pagereader.application.evaluation import Outcome
from pagereader.application.preparation import pinned
from pagereader.domain.answers import Answer, Question
from pagereader.domain.cases import NOTHING, Case, Source, Verdict
from pagereader.domain.page_streams import NEW, SAME, SAME_DOCUMENT, pairs
from pagereader.domain.pages import Picture, Region

RECORDED = Path(__file__).parents[2] / "data" / "page-streams"


def scan(width: int, height: int = 1000) -> bytes:
    """A page with a dark block in its top left corner."""
    image = Image.new("RGB", (width, height), "white")
    image.paste("black", (0, 0, width // 2, height // 4))
    file = BytesIO()
    image.save(file, "JPEG")
    return file.getvalue()


def test_a_kept_page_is_drawn_upright_and_whole(tmp_path: Path) -> None:
    keep_page(scan(750), tmp_path / "letter-0.pdf")
    picture = Image.open(BytesIO(draw([Region("letter-0", 1)], tmp_path).png)).convert("L")
    expected = Image.open(BytesIO(scan(750))).convert("L").resize(picture.size)
    assert picture.size == (1200, 1600)
    # Only the edge of the block may differ, by the way it was made larger.
    assert ImageChops.difference(picture, expected).point(lambda grey: grey > 40).getbbox() is None


def test_every_page_of_a_table_gets_its_own_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pages = [{"doc_id": "memo", "pg_id": number, "img": scan(750)} for number in (1, 0)]

    class ParquetFile:
        def __init__(self, table: BytesIO) -> None:
            assert table.read() == b"table"

        def iter_batches(self, batch_size: int, columns: list[str]) -> list[SimpleNamespace]:
            return [SimpleNamespace(to_pylist=lambda: pages)]

    monkeypatch.setitem(sys.modules, "pyarrow", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "pyarrow.parquet", SimpleNamespace(ParquetFile=ParquetFile))
    unpack(b"table", tmp_path)
    assert sorted(file.name for file in tmp_path.iterdir()) == ["memo-0.pdf", "memo-1.pdf"]


@pytest.mark.parametrize(("widths", "answer"), [((750, 750), SAME), ((750, 751), NEW), ((751, 750), NEW)])
def test_the_shape_of_both_pages_is_read_from_the_picture(
    widths: tuple[int, int], answer: str, tmp_path: Path
) -> None:
    for number, width in enumerate(widths):
        keep_page(scan(width), tmp_path / f"memo-{number}.pdf")
    picture = draw([Region("memo-0", 1), Region("memo-1", 1)], tmp_path)
    folder = PictureFolder(tmp_path / "pictures")
    folder.keep(picture)
    assert PageShape(folder).ask(picture.sha256, SAME_DOCUMENT).text == answer


def test_a_red_mark_in_the_margin_is_not_the_line_between_the_pages(tmp_path: Path) -> None:
    picture = BytesIO()
    joined = Image.new("RGB", (1200, 820), "white")
    joined.paste("red", (0, 406, 1200, 414))
    joined.paste("red", (0, 100, 30, 110))
    joined.save(picture, "PNG")
    folder = PictureFolder(tmp_path)
    folder.keep(Picture("marked", picture.getvalue(), ""))
    assert PageShape(folder).ask("marked", SAME_DOCUMENT).text == SAME


def outcome(case: Case, said: str) -> Outcome:
    return Outcome(case, "hash", Answer(said, (), 1.0, stopped=True), Verdict.RIGHT)


def test_the_published_score_stands_beside_calling_every_page_new() -> None:
    same, new, other = pairs({"1": ["a", "b", "b"]}, {"a": 2, "b": 1})
    text = breaks_as_text({"model": [outcome(same, "Yes"), outcome(new, "No"), outcome(other, "Yes")]})
    assert "model: F1 0.667" in text
    assert "1 found, 1 missed, 0 invented" in text
    assert "calling every page new: F1 0.800" in text


def test_another_set_has_no_such_score() -> None:
    case = Case("a", "maths", (Region("maths", 1),), Question("Which page?", 12), NOTHING, Source.LABEL)
    assert breaks_as_text({"model": [outcome(case, NOTHING)]}) == ""


def test_the_recorded_set_is_whole() -> None:
    cases, pins = load_cases(RECORDED), load_pins(RECORDED)
    assert len(cases) == 600
    assert all(pinned(case.regions, pins) for case in cases)
    assert {case.question for case in cases} == {SAME_DOCUMENT}
    assert all((case.group == "new document") == (case.truth == NEW) for case in cases)
    # The benchmark counts pages from 0, so only the first page of a document can start one.
    assert all((case.regions[1].document.endswith("-0")) == (case.truth == NEW) for case in cases)
