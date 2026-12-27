import re
from base64 import b64decode
from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from pagereader.adapters.book_page import book_page
from pagereader.domain.books import CheckedScan, Fault, Finding, Reading, Scan, Sheet
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Damage

GOOD = Reading(place=1, number=None, readable=True)


def html(documents: Path, *readings: Reading, findings: tuple[Finding, ...] = ()) -> str:
    """The page without the spaces and line breaks between its tags."""
    """A page of a scan that is not the published file, because every sheet is page 1."""
    placed = tuple(replace(reading, place=place) for place, reading in enumerate(readings, start=1))
    scan = Scan("maths-1", "maths", tuple(Sheet("book", 1) for _ in placed))
    page = book_page(
        "Maths <10>", CheckedScan(scan, placed, findings), documents, {"book": {}}, published=True
    )
    return re.sub(r"\s*([<>])\s*", r"\1", re.sub(r"\s+", " ", page))


def test_a_good_book_can_go_to_a_marker(documents: Path) -> None:
    page = html(documents, GOOD, GOOD)
    assert "This book can go to a marker." in page
    assert "Hold this book" not in page
    assert page.count("data:image/webp;base64,") == 2


def test_a_finding_holds_the_book_and_shows_the_page_beside_the_one_before(documents: Path) -> None:
    finding = Finding(3, Fault.MISSING, "The writing stops & a page is gone.")
    page = html(documents, GOOD, GOOD, GOOD, findings=(finding,))
    assert "Hold this book. Check page 3." in page
    assert "can go to a marker" not in page
    assert "The writing stops &amp; a page is gone." in page
    assert 'class="open" data-place="3" data-shows="2 3" data-found>Page 3: a page is missing here' in page
    assert page.count(", check this page") == 1


def test_a_repeated_page_is_shown_beside_its_copy(documents: Path) -> None:
    copy = replace(GOOD, number=15, repeats=1)
    page = html(documents, GOOD, GOOD, copy, findings=(Finding(3, Fault.REPEATED, "Same."),))
    assert 'data-place="3" data-shows="1 3" data-found data-same>' in page
    assert "<dt>Looks the same as</dt><dd>Page 1</dd>" in page


def test_several_findings_are_all_listed(documents: Path) -> None:
    findings = (Finding(1, Fault.UNREADABLE, "Blurred."), Finding(3, Fault.FOREIGN, "Another hand."))
    page = html(documents, GOOD, GOOD, GOOD, findings=findings)
    assert "Hold this book. 2 things to check." in page
    assert page.count('class="open"') == 2
    assert 'data-place="1" data-shows="1 2" data-found' in page


def test_a_number_jump_that_passed_is_explained(documents: Path) -> None:
    page = html(documents, replace(GOOD, number=21), GOOD, GOOD, replace(GOOD, number=27))
    assert "Printed 21 to 27" in page
    assert 'data-shows="2 3 4"' in page
    assert "No other reading shows a fault here." in page


@pytest.mark.parametrize("numbers", [(3, None, 5, None, 6), (3, 4, 32, 6, 32, 8, 9)])
def test_a_page_without_a_number_or_with_a_misread_one_is_no_jump(
    documents: Path, numbers: tuple[int | None, ...]
) -> None:
    page = html(documents, *(replace(GOOD, number=number) for number in numbers))
    assert 'class="open"' not in page


def test_what_could_not_be_told_is_not_shown_as_a_no(documents: Path) -> None:
    page = html(documents, replace(GOOD, readable=None), replace(GOOD, readable=False))
    assert (page.count("<dd>Could not tell</dd>"), page.count("<dd>No</dd>")) == (1, 1)


def test_the_page_needs_nothing_else_and_escapes_its_title(documents: Path) -> None:
    page = html(documents, GOOD)
    assert not any(text in page for text in ("http:", "https:", "<link", "@import", "Maths <10>"))
    assert '<html lang="en">' in page


def test_the_screen_is_light_only_and_no_picture_can_be_dragged(documents: Path) -> None:
    page = html(documents, GOOD, GOOD)
    assert "color-scheme: only light" in page
    assert not any(text in page for text in ("light-dark(", "prefers-color-scheme"))
    images = re.findall(r"<img [^>]+>", page)
    assert len(images) == 2
    assert all('draggable="false"' in image for image in images)
    # The large pictures are made by the script.
    assert page.count("new Image()") == page.count("image.draggable = false") == 1


def test_a_reading_for_every_page_is_needed(documents: Path) -> None:
    scan = Scan("maths-1", "maths", (Sheet("book", 1), Sheet("book", 1)))
    with pytest.raises(CannotContinue, match="one reading for each of its 2 pages"):
        book_page("Maths", CheckedScan(scan, (GOOD,), ()), documents, {"book": {}}, published=True)


def test_the_picture_inside_the_page_is_the_covered_one(documents: Path) -> None:
    checked = CheckedScan(Scan("maths-1", "maths", (Sheet("book", 1),)), (GOOD,), ())
    page = book_page("Maths", checked, documents, {"book": {1: [(0, 0, 1, 0.2)]}}, published=True)
    pictures = re.findall(r"base64,([^\"]+)", page)
    assert len(pictures) == 1
    darkest = Image.open(BytesIO(b64decode(pictures[0]))).convert("L").getextrema()[0]
    assert isinstance(darkest, int) and darkest > 150


def test_a_missing_page_is_shown_from_the_last_printed_number_across_the_maps(documents: Path) -> None:
    before, after = replace(GOOD, number=25), replace(GOOD, number=27)
    page = html(documents, GOOD, before, GOOD, GOOD, after, findings=(Finding(5, Fault.MISSING, "Jump.", 3),))
    assert 'data-place="5" data-shows="2 3 4 5" data-found' in page


def test_a_page_on_its_side_is_not_called_unreadable(documents: Path) -> None:
    sideways = replace(GOOD, readable=False)
    page = html(documents, GOOD, sideways, findings=(Finding(2, Fault.UNREADABLE, "Look."),))
    assert "Page 2: blurred or not the right way up" in page
    assert "<dt>Sharp and the right way up</dt><dd>No</dd>" in page
    assert "page unreadable" not in page


@pytest.mark.parametrize(
    ("sheets", "found", "said"),
    [
        ((Sheet("book", 1),), True, True),
        ((Sheet("book", 1),), False, False),
        ((Sheet("book", 1, Damage.TURNED),), True, False),
        ((Sheet("book", 1), Sheet("other", 1)), True, False),
    ],
)
def test_a_fault_is_said_to_be_in_the_published_file_only_when_that_file_is_unchanged(
    documents: Path, sheets: tuple[Sheet, ...], found: bool, said: bool
) -> None:
    (documents / "other.pdf").write_bytes((documents / "book.pdf").read_bytes())
    readings = tuple(replace(GOOD, place=place) for place in range(1, len(sheets) + 1))
    findings = (Finding(1, Fault.UNREADABLE, "Look."),) if found else ()
    checked = CheckedScan(Scan("book", "maths", sheets), readings, findings)
    page = book_page("Maths", checked, documents, {"book": {}, "other": {}}, published=True)
    assert ("Any fault here is in that file" in page) is said


@pytest.mark.parametrize("covered", [False, True])
@pytest.mark.parametrize("published", [False, True])
def test_a_book_is_said_to_be_published_or_covered_only_when_it_is(
    documents: Path, published: bool, covered: bool
) -> None:
    finding = Finding(1, Fault.UNREADABLE, "Look.")
    checked = CheckedScan(Scan("book", "maths", (Sheet("book", 1),)), (GOOD,), (finding,))
    page = book_page("Maths", checked, documents, {"book": {}} if covered else None, published=published)
    assert ("This is the published PDF, unchanged." in page) is published
    assert ("Grey boxes cover names, roll numbers and signatures." in page) is covered
    assert ("Names and roll numbers are not covered. Keep this file on this computer." in page) is not covered


def test_what_the_clerk_must_know_is_on_the_screen_too(documents: Path) -> None:
    checked = CheckedScan(Scan("new", "new", (Sheet("book", 1),)), (replace(GOOD, readable=None),), ())
    page = book_page("New", checked, documents, None, published=False, notes=["No page number was read."])
    assert "No page number was read." in page
    assert re.search(r"Sharp and the right way up\s*(?:<[^>]+>\s*)+Could not tell", page)
