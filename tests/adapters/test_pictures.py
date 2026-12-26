from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageDraw, ImageFilter
from pypdfium2 import PdfBitmap, PdfDocument, PdfImage, PdfMatrix, PdfPage, raw

from pagereader.adapters.pictures import PictureFolder, draw, steepest_step
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Damage, Picture, Pin, Region

TOP = Region("book", 1, (0, 0.25))


def opened(picture: Picture) -> Image.Image:
    return Image.open(BytesIO(picture.png))


def test_a_page_is_drawn_at_the_fixed_width(documents: Path) -> None:
    assert opened(draw([Region("book", 1)], documents)).size == (1200, 800)


def test_a_page_is_drawn_once_for_all_its_views(documents: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    drawn: list[int] = []
    render = PdfPage.render

    def counted(page: PdfPage, **how: Any) -> PdfBitmap:
        drawn.append(1)
        return render(page, **how)

    monkeypatch.setattr(PdfPage, "render", counted)
    for region in (TOP, Region("book", 1), Region("book", 1, from_below=True)):
        draw([region], documents)
    assert len(drawn) == 1


def test_a_file_that_was_replaced_is_drawn_again(documents: Path) -> None:
    draw([TOP], documents)
    file = documents / "book.pdf"
    with PdfDocument(file) as document:
        document[0].set_rotation(180)
        document.save(documents / "turned.pdf")
    (documents / "turned.pdf").replace(file)
    assert opened(draw([Region("book", 1, (0.75, 1))], documents)).getpixel((600, 180)) == (0, 0, 0)


def test_a_band_is_cut_out(documents: Path) -> None:
    image = opened(draw([TOP], documents))
    assert image.size == (1200, 200)
    assert image.getpixel((600, 20)) == (0, 0, 0)
    assert image.getpixel((600, 150)) == (255, 255, 255)


def test_two_regions_are_joined_with_a_red_line_between(documents: Path) -> None:
    image = opened(draw([TOP, TOP], documents))
    assert image.size == (1200, 420)
    assert image.getpixel((600, 210)) == (255, 0, 0)
    assert image.getpixel((600, 240)) == (0, 0, 0)


def test_a_turned_page_is_upside_down_before_its_band_is_cut_out(documents: Path) -> None:
    image = opened(draw([Region("book", 1, (0.75, 1), Damage.TURNED)], documents))
    assert image.size == (1200, 200)
    assert image.getpixel((600, 180)) == (0, 0, 0)
    assert image.getpixel((600, 50)) == (255, 255, 255)


def test_seen_from_below_a_page_shows_its_lower_edge_first(documents: Path) -> None:
    from_below = draw([Region("book", 1, (0.75, 1), from_below=True)], documents)
    assert from_below.sha256 == draw([Region("book", 1, (0.75, 1), Damage.TURNED)], documents).sha256
    turned_back = draw([Region("book", 1, (0, 0.25), Damage.TURNED, from_below=True)], documents)
    assert turned_back.sha256 == draw([TOP], documents).sha256


def test_a_blurred_page_keeps_its_layout_but_no_sharp_edge(documents: Path) -> None:
    sharp, blurred = (
        opened(draw([Region("book", 1, damage=damage)], documents)).convert("L").crop((600, 0, 601, 800))
        for damage in (None, Damage.BLURRED)
    )
    # The black bar ends at row 80. A letter is a few pixels wide, so an edge this soft hides it.
    assert (sharp.tobytes()[75], sharp.tobytes()[95]) == (0, 255)
    assert (blurred.tobytes()[10], blurred.tobytes()[150]) == (0, 255)
    assert all(40 < blurred.tobytes()[row] < 235 for row in (75, 95))


def test_the_hash_is_of_the_pixels(documents: Path) -> None:
    first, again = draw([TOP], documents), draw([TOP], documents)
    assert first.sha256 == again.sha256 != draw([Region("book", 1)], documents).sha256


@pytest.mark.parametrize(
    ("regions", "message"),
    [
        ([Region("book", 2)], "blank"),
        ([TOP, Region("book", 2)], "blank"),
        ([Region("book", 3)], "2 pages"),
        ([Region("lost", 1)], "fetch"),
    ],
)
def test_a_picture_that_would_mislead_is_refused(
    regions: list[Region], message: str, documents: Path
) -> None:
    with pytest.raises(CannotContinue, match=message):
        draw(regions, documents)


def test_a_kept_picture_can_be_found_by_its_hash(documents: Path, tmp_path: Path) -> None:
    folder, picture = PictureFolder(tmp_path / "pictures"), draw([TOP], documents)
    assert picture.sha256 not in folder
    folder.keep(picture)
    assert picture.sha256 in folder
    assert folder.file(picture.sha256).read_bytes() == picture.png


def test_a_picture_that_was_never_kept_is_a_loud_error(tmp_path: Path) -> None:
    with pytest.raises(CannotContinue, match="fetch"):
        PictureFolder(tmp_path).file("0" * 64)


@pytest.mark.parametrize(("blur", "sharp"), [(0, True), (3, False), (12, False)])
def test_a_page_with_soft_edges_is_out_of_focus(blur: int, sharp: bool) -> None:
    page = Image.new("RGB", (400, 400), "white")
    for left in range(20, 400, 40):
        ImageDraw.Draw(page).rectangle((left, 20, left + 3, 380), fill="black")  # a pen stroke is as wide
    steepest = steepest_step(page.filter(ImageFilter.GaussianBlur(blur)))
    assert Pin("page", steepest=steepest).sharp is sharp


def test_only_a_whole_page_has_a_look_and_a_hand(documents: Path) -> None:
    strip = draw([TOP], documents)
    assert (strip.look, strip.hand, strip.steepest) == ("", None, None)
    whole = draw([Region("book", 1)], documents)
    assert None not in (whole.hand, whole.steepest)


def typed_page(folder: Path, name: str, text: str, scanned: bool = True) -> Picture:
    """A page of a scanner, with some text that a program typed on top."""
    with PdfDocument.new() as document:
        page = document.new_page(200, 300)
        if scanned:
            jpeg = BytesIO()
            lines = Image.new("L", (200, 300), "white")
            ImageDraw.Draw(lines).rectangle((20, 100, 180, 120), fill="black")
            lines.save(jpeg, "JPEG")
            image = PdfImage.new(document)
            image.load_jpeg(jpeg, inline=True)
            image.set_matrix(PdfMatrix().scale(200, 300))
            page.insert_obj(image)
        if text:
            typed = raw.FPDFPageObj_NewTextObj(document.raw, b"Helvetica", 12.0)
            raw.FPDFText_SetText(typed, (raw.FPDF_WCHAR * (len(text) + 1))(*map(ord, text)))
            raw.FPDFPageObj_Transform(typed, 1, 0, 0, 1, 10, 270)
            raw.FPDFPage_InsertObject(page.raw, typed)
        page.gen_content()
        document.save(folder / f"{name}.pdf")
    return draw([Region(name, 1)], folder)


def test_a_number_typed_on_a_scan_is_not_part_of_the_page(tmp_path: Path) -> None:
    assert typed_page(tmp_path, "stamped", "298").sha256 == typed_page(tmp_path, "scan", "").sha256


def test_a_scan_with_much_typed_text_stays_as_it_is(tmp_path: Path) -> None:
    text = "Some scanners write the letters they recognised " * 3
    assert typed_page(tmp_path, "typed", text).sha256 != typed_page(tmp_path, "scan", "").sha256


def test_a_page_that_is_only_typed_keeps_its_text(tmp_path: Path) -> None:
    assert typed_page(tmp_path, "typed", "298", scanned=False).png
