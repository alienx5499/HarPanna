"""The public benchmark's files, and the two answers to it that need no model."""

import time
from collections.abc import Mapping, Sequence
from importlib import import_module
from io import BytesIO
from pathlib import Path
from types import ModuleType

from PIL import Image
lazy import numpy as np
lazy import pypdfium2

from ..application.evaluation import Outcome
from ..domain.answers import Answer, Question
from ..domain.errors import CannotContinue
from ..domain.page_streams import NEW, SAME, SAME_DOCUMENT, Breaks
from .pictures import GAP, LINE_TOP, PictureFolder


def parquet_reader() -> ModuleType:
    """Only drawing the pictures again needs this package, so it is not installed with the project."""
    try:
        return import_module("pyarrow.parquet")
    except ImportError:
        raise CannotContinue(
            "The pages of this set are in parquet files. "
            "Run: uv run --with pyarrow==27.0.0 pagereader fetch data/page-streams"
        ) from None


def unpack(table: bytes, folder: Path) -> None:
    """Every page of the table as a PDF of its own, named document-page.pdf."""
    rows = parquet_reader().ParquetFile(BytesIO(table))
    for batch in rows.iter_batches(batch_size=100, columns=["doc_id", "pg_id", "img"]):
        for page in batch.to_pylist():
            keep_page(page["img"], folder / f"{page['doc_id']}-{page['pg_id']}.pdf")


def keep_page(jpeg: bytes, file: Path) -> None:
    """The JPEG goes into the PDF as it is, so nothing of the scan is lost."""
    with pypdfium2.PdfDocument.new() as document:
        image = pypdfium2.PdfImage.new(document)
        image.load_jpeg(BytesIO(jpeg), inline=True)
        size = image.get_px_size()
        image.set_matrix(pypdfium2.PdfMatrix().scale(*size))
        page = document.new_page(*size)
        page.insert_obj(image)
        page.gen_content()
        document.save(file)


class PageShape:
    """The baseline: two pages of one document were often cropped to the same shape."""

    identity = "same shape means same document"

    def __init__(self, pictures: PictureFolder) -> None:
        self._pictures = pictures

    def ask(self, picture: str, question: Question) -> Answer:
        start = time.perf_counter()
        # Both pages are drawn equally wide, so the same shape means the same height.
        with Image.open(self._pictures.file(picture)) as image:
            above = _line_between(image) - LINE_TOP
            below = image.height - GAP - above
        text = SAME if above == below else NEW
        return Answer(text, (), round(time.perf_counter() - start, 3), stopped=True)


def _line_between(joined: Image.Image) -> int:
    """The first row of the red line. A red mark in the margin does not go from edge to edge."""
    red = (255, 0, 0)
    edge = np.asarray(joined.crop((0, 0, 1, joined.height)))[:, 0]
    for row in np.flatnonzero((edge == red).all(axis=1)).tolist():
        if joined.crop((0, row, joined.width, row + 1)).getcolors(1) == [(joined.width, red)]:
            return row
    raise CannotContinue("This picture has no red line, so it does not show two pages.")


def breaks_as_text(results: Mapping[str, Sequence[Outcome]]) -> str:
    """The benchmark's own score, one line for each reader. Empty for a set that asks something else."""
    outcomes = next(iter(results.values()))
    if any(outcome.case.question != SAME_DOCUMENT for outcome in outcomes):
        return ""
    truths = [outcome.case.truth for outcome in outcomes]
    lines = {name: Breaks.of((o.answer.text, o.case.truth) for o in found) for name, found in results.items()}
    lines["calling every page new"] = Breaks.of((NEW, truth) for truth in truths)
    return "\n".join(["First pages of documents, page-level score of TABME++:", *map(_line, lines.items())])


def _line(named: tuple[str, Breaks]) -> str:
    name, breaks = named
    low, high = breaks.f1_interval
    return (
        f"{name}: F1 {breaks.f1:.3f} (95% interval {low:.3f} to {high:.3f}), "
        f"precision {breaks.precision:.3f}, recall {breaks.recall:.3f}. "
        f"{breaks.found} found, {breaks.missed} missed, {breaks.invented} invented"
    )
