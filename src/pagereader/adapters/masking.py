"""Covers names, roll numbers and signatures in the pixels of a page, before anyone else sees the picture."""

import json
from collections.abc import Mapping, Sequence
from io import BytesIO
from pathlib import Path

from PIL import Image

from ..domain.books import Sheet
from ..domain.errors import CannotContinue
from ..domain.pages import Damage, Region
from .pictures import draw

COVER = "#b9b9b4"

type Box = tuple[float, float, float, float]
"""Left, top, right and bottom edge, as shares of the page width and height."""
type Masks = Mapping[str, Mapping[int, Sequence[Box]]]
"""The boxes to cover, by document and page. A document without any was looked at and has none."""


def load_masks(file: Path) -> Masks:
    documents = json.loads(file.read_text(encoding="utf-8"))
    return {
        name: {
            int(page): [_box(edges, f"{file}: {name}, page {page}") for edges in boxes]
            for page, boxes in pages.items()
        }
        for name, pages in documents.items()
    }


def masked_page(sheet: Sheet, documents: Path, masks: Masks | None) -> Image.Image:
    """The page with its boxes. A new book has no masks at all: nobody has looked, so nothing is covered."""
    if masks is not None and sheet.document not in masks:
        raise CannotContinue(
            f"Nobody has looked for names in {sheet.document}. Look at every page and add it to masks.json."
        )
    drawn = draw([Region(sheet.document, sheet.page, damage=sheet.damage)], documents, even_blank=True)
    image = Image.open(BytesIO(drawn.png)).convert("RGB")
    boxes = masks[sheet.document].get(sheet.page, ()) if masks is not None else ()
    for left, top, right, bottom in boxes:
        if sheet.damage is Damage.TURNED:
            left, top, right, bottom = 1 - right, 1 - bottom, 1 - left, 1 - top
        image.paste(
            COVER,
            (
                int(left * image.width),
                int(top * image.height),
                round(right * image.width),
                round(bottom * image.height),
            ),
        )
    return image


def _box(edges: Sequence[float], where: str) -> Box:
    match edges:
        case [left, top, right, bottom] if 0 <= left < right <= 1 and 0 <= top < bottom <= 1:
            return left, top, right, bottom
    raise CannotContinue(
        f"{where}: {edges} is not a box. Give left, top, right, bottom as shares from 0 to 1."
    )
