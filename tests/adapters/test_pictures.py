from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageDraw

from pagereader.adapters.pictures import PictureFolder, draw, look
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import LOOK_HEIGHT, LOOK_WIDTH, Damage, Picture, Region, likeness

TOP = Region("book", 1, (0, 0.25))


def opened(picture: Picture) -> Image.Image:
    return Image.open(BytesIO(picture.png))


def test_a_page_is_drawn_at_the_fixed_width(documents: Path) -> None:
    assert opened(draw([Region("book", 1)], documents)).size == (1200, 800)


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


def test_a_page_scanned_again_looks_the_same_and_another_page_does_not() -> None:
    first, other = (Image.new("L", (1200, 1600), "white") for _ in range(2))
    for line in range(20):
        ImageDraw.Draw(first).text((90, 80 * line), "written " * (3 + line % 4), "black", font_size=50)
        ImageDraw.Draw(other).text((90, 80 * line), "written " * (3 + line % 3), "black", font_size=50)
    again = ImageChops.offset(first, 12, 9).point(lambda grey: grey * 9 // 10 + 10)
    assert len(look(first)) == LOOK_WIDTH * LOOK_HEIGHT
    assert likeness(look(first), look(again)) > 0.95
    assert likeness(look(first), look(other)) < 0.9


def test_a_look_that_is_made_in_another_way_must_be_pinned_again() -> None:
    page = Image.linear_gradient("L").resize((1200, 1600))
    ImageDraw.Draw(page).rectangle((200, 300, 900, 500), fill="black")
    # `fetch` keeps the pins of pictures it has. If this fails, run `fetch --renew` on every set of scans.
    assert sha256(look(page).encode()).hexdigest()[:16] == "c56706a67d9a5693"
