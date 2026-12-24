from collections import Counter
from pathlib import Path

import pytest

from pagereader.adapters.case_files import load_documents
from pagereader.adapters.scan_files import load_books, load_scans, save_scans
from pagereader.domain.books import Fault, Planted, Scan, Sheet
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Damage
from pagereader.domain.planting import Kind, plant

RECORDED = Path(__file__).parents[2] / "data" / "answer-books"
SEED = 2018
"""scans.jsonl was made with this seed."""


def test_scans_survive_saving(tmp_path: Path) -> None:
    scans = [
        Scan("maths", "sums", (Sheet("maths", 1), Sheet("maths", 2))),
        Scan("maths-blurred", "sums", (Sheet("maths", 1, Damage.BLURRED),), Planted(Fault.UNREADABLE, 1)),
    ]
    save_scans(tmp_path, scans)
    assert load_scans(tmp_path) == scans


@pytest.mark.parametrize(("good", "bad"), [('"map"', '"mop"'), ('"pages"', '"pagse"'), ("]]", "], 3]")])
def test_a_faulty_page_table_is_refused(good: str, bad: str, tmp_path: Path) -> None:
    text = '{"maths": {"group": "sums", "pages": [[3, "written"], [null, "map"]]}}'
    (tmp_path / "pages.json").write_text(text)
    assert [page.kind for page in load_books(tmp_path)[0].pages] == [Kind.WRITTEN, Kind.MAP]
    (tmp_path / "pages.json").write_text(text.replace(good, bad))
    with pytest.raises(CannotContinue, match=r"pages\.json cannot be used"):
        load_books(tmp_path)


def test_the_recorded_page_table_covers_every_document() -> None:
    books = load_books(RECORDED)
    assert [book.document for book in books] == [document.name for document in load_documents(RECORDED)]
    kinds = Counter(page.kind for book in books for page in book.pages)
    assert kinds == {Kind.WRITTEN: 442, Kind.GRAPH: 2, Kind.MAP: 5, Kind.COVER: 5}
    assert {book.document: book.real_fault for book in books if book.real_fault} == {
        "12-028_political_sc": Planted(Fault.UNREADABLE, 26),
        "12-029_geography": Planted(Fault.MISSING, 27),
        "12-12_055_accountancy": Planted(Fault.REPEATED, 14),
    }


def test_the_recorded_scans_can_be_made_again() -> None:
    assert load_scans(RECORDED) == plant(load_books(RECORDED), SEED)
