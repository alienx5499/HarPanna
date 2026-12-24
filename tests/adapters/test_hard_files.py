"""Files a school may hand in that are not a clean scan, and a run that stops while it keeps a picture."""

from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from pagereader.adapters.pictures import Blank, PictureFolder, draw
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Picture, Region

INK = b"<</Length 27>>stream\n1 0 0 rg 0 0 100 50 re f   \nendstream"
"""A red box in the lower left corner of the page."""
LOCK = b"/Encrypt<</Filter/Standard/V 1/R 2/P -4/O(" + b"o" * 32 + b")/U(" + b"u" * 32 + b")>>/ID[(a)(a)]"


def pdf(folder: Path, *pages: bytes, trailer: bytes = b"") -> Path:
    """Write book.pdf by hand, because no installed package makes locked or turned pages."""
    kids = b" ".join(b"%d 0 R" % number for number in range(4, 4 + len(pages)))
    entries = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Count %d/Kids[%s]>>" % (len(pages), kids),
        INK,
        *(b"<</Type/Page/Parent 2 0 R/Contents 3 0 R" + page + b">>" for page in pages),
    ]
    body = b"".join(b"%d 0 obj\n%s\nendobj\n" % entry for entry in enumerate(entries, start=1))
    file = folder / "book.pdf"
    file.write_bytes(b"%PDF-1.7\n" + body + b"trailer\n<</Root 1 0 R" + trailer + b">>\n%%EOF\n")
    return file


def drawn(folder: Path, page: int) -> Image.Image:
    return Image.open(BytesIO(draw([Region("book", page)], folder).png))


def test_pages_of_mixed_size_all_get_the_same_width(tmp_path: Path) -> None:
    pdf(tmp_path, b"/MediaBox[0 0 600 800]", b"/MediaBox[0 0 800 600]", b"/MediaBox[0 0 14400 14400]")
    assert [drawn(tmp_path, page).size for page in (1, 2, 3)] == [(1200, 1600), (1200, 900), (1200, 1200)]


def test_a_page_is_drawn_the_way_its_own_flag_turns_it(tmp_path: Path) -> None:
    pdf(tmp_path, b"/MediaBox[0 0 600 800]", b"/MediaBox[0 0 600 800]/Rotate 90")
    upright, turned = drawn(tmp_path, 1), drawn(tmp_path, 2)
    assert (upright.size, turned.size) == ((1200, 1600), (1200, 900))
    # A quarter turn clockwise brings the lower left corner to the upper left.
    assert upright.getpixel((20, 1580)) == turned.getpixel((20, 20)) == (255, 0, 0)


def test_empty_paper_is_drawn_only_when_asked_for(tmp_path: Path) -> None:
    pdf(tmp_path, b"/MediaBox[0 0 600 800]")
    full, empty = Region("book", 1, (0.5, 1)), Region("book", 1, (0, 0.5))
    with pytest.raises(Blank, match="blank"):
        draw([full, empty], tmp_path)
    alone, joined = (draw(regions, tmp_path, even_blank=True) for regions in ([empty], [full, empty]))
    assert Image.open(BytesIO(alone.png)).getextrema() == ((255, 255),) * 3
    assert Image.open(BytesIO(joined.png)).size == (1200, 1620)
    assert draw([full], tmp_path) == draw([full], tmp_path, even_blank=True)


def test_a_locked_file_says_so(tmp_path: Path) -> None:
    pdf(tmp_path, b"/MediaBox[0 0 600 800]", trailer=LOCK)
    with pytest.raises(CannotContinue, match=r"book\.pdf is locked"):
        drawn(tmp_path, 1)


@pytest.mark.parametrize("content", [b"", b"a letter, not a scan", b"%PDF-1.7\n1 0 obj\n<</Type/Cat"])
def test_a_file_that_is_no_whole_pdf_says_so(tmp_path: Path, content: bytes) -> None:
    (tmp_path / "book.pdf").write_bytes(content)
    with pytest.raises(CannotContinue, match=r"book\.pdf is empty, damaged or not a PDF"):
        drawn(tmp_path, 1)


def test_a_pdf_without_pages_says_so(tmp_path: Path) -> None:
    pdf(tmp_path)
    with pytest.raises(CannotContinue, match=r"book\.pdf is empty, damaged or not a PDF"):
        drawn(tmp_path, 1)


def test_a_damaged_page_is_named(tmp_path: Path) -> None:
    file = pdf(tmp_path, b"/MediaBox[0 0 600 800]", b"/MediaBox[0 0 600 800]")
    file.write_bytes(file.read_bytes().replace(b"5 0 obj\n<</Type/Page/", b"5 0 obj\n<</Type/Font/"))
    assert drawn(tmp_path, 1).width == 1200
    with pytest.raises(CannotContinue, match="book/2 0-1 cannot be drawn"):
        drawn(tmp_path, 2)


def test_a_page_too_long_to_draw_is_refused(tmp_path: Path) -> None:
    pdf(tmp_path, b"/MediaBox[0 0 100 1000]", b"/MediaBox[0 0 100 1001]")
    assert drawn(tmp_path, 1).size == (1200, 12000)
    with pytest.raises(CannotContinue, match="book/2 0-1 is more than 10 times as long as it is wide"):
        drawn(tmp_path, 2)


def test_a_picture_that_was_half_written_when_the_run_stopped_does_not_count_as_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder, picture = PictureFolder(tmp_path), Picture("0" * 64, b"all of the picture", "")

    def stop(file: Path, content: bytes) -> None:
        file.open("wb").write(content[:3])
        raise KeyboardInterrupt

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr(Path, "write_bytes", stop)
        folder.keep(picture)
    assert picture.sha256 not in folder
    folder.keep(picture)
    assert folder.file(picture.sha256).read_bytes() == picture.png
