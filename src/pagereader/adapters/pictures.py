from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from math import ceil, nextafter
from pathlib import Path
from threading import Lock

from PIL import Image, ImageChops, ImageFilter

# Lazy here and in the other adapters: most commands read recordings and draw nothing.
lazy import numpy as np
lazy import pypdfium2

from ..domain.errors import CannotContinue
from ..domain.pages import PAGE_WIDTH, Damage, Picture, Region, picture_key
from .handwriting import measure, nth

FAINTEST = 60
"""Darkest and lightest grey must be further apart than this, or there is nothing to read."""
GAP, LINE_TOP, LINE_BOTTOM = 20, 6, 14
BLUR = 12
"""Radius in pixels. On the six pages looked at, no word can be read at 12 and a few can at 9."""
PACKED = 2
"""How hard a PNG is packed. The usual 6 takes twice the time and saves a fifteenth of the space."""
LONGEST = 10
"""Times the width of a page. Every page is drawn equally wide, so a longer one could fill the memory."""
STAMP = 100
"""Letters. Fewer on a scan are a stamp. More can be the page itself, as letters that a scanner recognised."""

ONE_AT_A_TIME = Lock()
"""PDFium must not be used by two threads at once."""


class Blank(CannotContinue):
    """Only empty paper, so a reader has nothing to answer from."""


def draw(regions: Sequence[Region], documents: Path) -> Picture:
    """The regions as one picture, and what can be measured on it."""
    image = joined(regions, documents)
    if [region.band for region in regions] != [(0, 1)]:
        return Picture(pixel_hash(image), _packed(image), "")
    # Packing takes about as long as measuring, and neither needs the other.
    with ThreadPoolExecutor(1) as beside:
        png = beside.submit(_packed, image)
        grey = image.convert("L")
        look, hand = measure(grey)
        return Picture(pixel_hash(image), png.result(), look, hand, steepest_step(grey))


def joined(regions: Sequence[Region], documents: Path, *, even_blank: bool = False) -> Image.Image:
    """The regions from top to bottom with a red line between them."""
    parts = [_part(region, documents, even_blank) for region in regions]
    image = Image.new("RGB", (max(p.width for p in parts), sum(p.height + GAP for p in parts) - GAP), "white")
    top = 0
    for part in parts:
        if top:
            image.paste("red", (0, top - GAP + LINE_TOP, image.width, top - GAP + LINE_BOTTOM))
        image.paste(part, (0, top))
        top += part.height + GAP
    return image


def _packed(image: Image.Image) -> bytes:
    file = BytesIO()
    image.save(file, "PNG", compress_level=PACKED)
    return file.getvalue()


def steepest_step(image: Image.Image) -> int:
    """From one pixel to the next on its right. The highest thousandth is left out: dust is sharp too."""
    grey = image.convert("L")
    left, right = (grey.crop((at, 0, at + grey.width - 1, grey.height)) for at in (0, 1))
    steps = ImageChops.difference(left, right).histogram()
    place = 99.9 / 100 * (sum(steps) - 1)
    below, above = nth(steps, int(place)), nth(steps, ceil(place))
    return int(below + (above - below) * (place % 1))


def pixel_hash(image: Image.Image) -> str:
    return sha256(f"{image.mode} {image.size} ".encode() + image.tobytes()).hexdigest()


def open_pdf(file: Path) -> pypdfium2.PdfDocument:
    """The document, to be used in a `with` block. Its length is the number of its pages."""
    try:
        return pypdfium2.PdfDocument(file)
    except pypdfium2.PdfiumError as error:
        if error.err_code in (pypdfium2.raw.FPDF_ERR_PASSWORD, pypdfium2.raw.FPDF_ERR_SECURITY):
            raise CannotContinue(f"{file} is locked. Save a copy without a password and use that.") from error
        raise CannotContinue(f"{file} is empty, damaged or not a PDF. Scan or download it again.") from error


def _remove_stamp(page: pypdfium2.PdfPage) -> None:
    """Takes off what a program typed on a scan. An archive's own page numbers would be read as the book's."""
    kinds = pypdfium2.raw
    if not any(page.get_objects(filter=[kinds.FPDF_PAGEOBJ_IMAGE])):
        return
    with closing(page.get_textpage()) as letters:
        typed = [
            each
            for each in page.get_objects(filter=[kinds.FPDF_PAGEOBJ_TEXT], max_depth=1, textpage=letters)
            if kinds.FPDFTextObj_GetTextRenderMode(each) != kinds.FPDF_TEXTRENDERMODE_INVISIBLE
        ]
        length = sum(len(each.extract()) for each in typed)
    if length < STAMP:
        for each in typed:
            page.remove_obj(each)


def whole_page(page: pypdfium2.PdfPage) -> Image.Image:
    # The renderer rounds the width up, so a scale one step too large would give an extra pixel.
    scale = nextafter(PAGE_WIDTH / page.get_width(), 0)
    image: Image.Image = page.render(scale=scale).to_pil().convert("RGB")
    return image


def _part(region: Region, documents: Path, even_blank: bool) -> Image.Image:
    name, file = picture_key([region]), documents / f"{region.document}.pdf"
    if not file.exists():
        raise CannotContinue(f"{file} is not here. Run `fetch` on this set first.")
    with ONE_AT_A_TIME:
        image = _drawn(file, region.page, file.stat().st_mtime_ns)
    if (region.damage is Damage.TURNED) != region.from_below:
        image = image.transpose(Image.Transpose.ROTATE_180)
    top, bottom = (round(edge * image.height) for edge in region.band)
    image = image.crop((0, top, image.width, bottom))
    # Checked per part: in a joined picture the red line alone would pass for something to read.
    # Not with getextrema, which holds up the other pages that are being drawn.
    if np.ptp(np.asarray(image.convert("L"))) <= FAINTEST and not even_blank:
        raise Blank(f"{name} came out blank. Look at the page; if it is empty, remove the case.")
    return image.filter(ImageFilter.GaussianBlur(BLUR)) if region.damage is Damage.BLURRED else image


@lru_cache(maxsize=4)
def _drawn(file: Path, number: int, _saved: int) -> Image.Image:
    """The whole page. The last few are remembered, because the views of a page are asked for in a row.

    `_saved` is when the file was last written, so a file that was replaced is drawn again.
    """
    name = picture_key([Region(file.stem, number)])
    with open_pdf(file) as document:
        if number > len(document):
            raise CannotContinue(f"{name} does not exist: the document has {len(document)} pages.")
        try:
            page = document[number - 1]
        except pypdfium2.PdfiumError as error:
            raise CannotContinue(f"{name} cannot be drawn: this page of {file} is damaged.") from error
        if page.get_height() > LONGEST * page.get_width():
            raise CannotContinue(f"{name} is more than {LONGEST} times as long as it is wide.")
        _remove_stamp(page)
        return whole_page(page)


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
        # Under another name first, so a stopped run never leaves half a picture that counts as kept.
        draft = self._path(f"{picture.sha256}.draft")
        draft.write_bytes(picture.png)
        draft.replace(self._path(picture.sha256))

    def _path(self, picture: object) -> Path:
        return self._folder / f"{picture}.png"
