from collections.abc import Sequence
from hashlib import sha256
from io import BytesIO
from math import nextafter
from pathlib import Path

import pypdfium2
from PIL import Image, ImageFilter, ImageOps, ImageStat

from ..domain.errors import CannotContinue
from ..domain.pages import LOOK_HEIGHT, LOOK_WIDTH, PAGE_WIDTH, Damage, Picture, Region

FAINTEST = 60
"""Darkest and lightest grey must be further apart than this, or there is nothing to read."""
GAP, LINE_TOP, LINE_BOTTOM = 20, 6, 14
BLUR = 12
"""Radius in pixels. On the six pages looked at, no word can be read at 12 and a few can at 9."""


def draw(regions: Sequence[Region], documents: Path) -> Picture:
    """The regions as one picture, joined top to bottom with a red line between them."""
    parts = [_part(region, documents) for region in regions]
    image = Image.new("RGB", (max(p.width for p in parts), sum(p.height + GAP for p in parts) - GAP), "white")
    top = 0
    for part in parts:
        if top:
            image.paste("red", (0, top - GAP + LINE_TOP, image.width, top - GAP + LINE_BOTTOM))
        image.paste(part, (0, top))
        top += part.height + GAP
    file = BytesIO()
    image.save(file, "PNG")
    return Picture(pixel_hash(image), file.getvalue(), look(image))


def pixel_hash(image: Image.Image) -> str:
    return sha256(f"{image.mode} {image.size} ".encode() + image.tobytes()).hexdigest()


def look(image: Image.Image) -> str:
    small = image.convert("L").resize((LOOK_WIDTH, LOOK_HEIGHT), Image.Resampling.BOX)
    # Smoothed, because a line of writing that moves by half a pixel would change the copy too much.
    even = ImageOps.autocontrast(small.filter(ImageFilter.GaussianBlur(1)))
    return "".join(f"{grey >> 4:x}" for grey in even.tobytes())


def _part(region: Region, documents: Path) -> Image.Image:
    file = documents / f"{region.document}.pdf"
    if not file.exists():
        raise CannotContinue(f"{file} is not here. Run `fetch` on this set first.")
    with pypdfium2.PdfDocument(file) as document:
        if region.page > len(document):
            raise CannotContinue(f"{region} does not exist: the document has {len(document)} pages.")
        page = document[region.page - 1]
        # The renderer rounds the width up, so a scale one step too large would give an extra pixel.
        scale = nextafter(PAGE_WIDTH / page.get_width(), 0)
        image: Image.Image = page.render(scale=scale).to_pil().convert("RGB")
    if region.damage is Damage.TURNED:
        image = image.transpose(Image.Transpose.ROTATE_180)
    top, bottom = (round(edge * image.height) for edge in region.band)
    image = image.crop((0, top, image.width, bottom))
    # Checked per part: in a joined picture the red line alone would pass for something to read.
    darkest, lightest = ImageStat.Stat(image.convert("L")).extrema[0]
    if lightest - darkest <= FAINTEST:
        raise CannotContinue(f"{region} came out blank. Look at the page; if it is empty, remove the case.")
    return image.filter(ImageFilter.GaussianBlur(BLUR)) if region.damage is Damage.BLURRED else image


class PictureFolder:
    """Drawn pictures on this machine, each under the hash of its pixels."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def __contains__(self, picture: object) -> bool:
        return self._path(picture).exists()

    def file(self, picture: str) -> Path:
        if picture not in self:
            raise CannotContinue(
                f"Picture {picture[:12]} is not on this machine. Run `fetch` on this set first."
            )
        return self._path(picture).absolute()

    def keep(self, picture: Picture) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        self._path(picture.sha256).write_bytes(picture.png)

    def _path(self, picture: object) -> Path:
        return self._folder / f"{picture}.png"
