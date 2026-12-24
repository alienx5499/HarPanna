from base64 import b64encode
from collections.abc import Mapping, Sequence

from ..application.evaluation import Outcome, Row
from ..domain.cases import Verdict
from .pictures import PictureFolder
from .result_table import HEADINGS, cells
from .templates import template


def results_page(
    title: str,
    rows: Sequence[Row],
    results: Mapping[str, Sequence[Outcome]],
    pictures: PictureFolder,
    price_per_hour: float | None,
) -> str:
    """One HTML file with everything inside. It holds page pictures, so it stays on this machine."""

    def inline(picture: str) -> str | None:
        return b64encode(pictures.file(picture).read_bytes()).decode() if picture in pictures else None

    return template("results_page.html").render(
        title=title,
        headings=HEADINGS,
        lines=[cells(row, price_per_hour) for row in rows],
        failures={name: [o for o in found if o.verdict != Verdict.RIGHT] for name, found in results.items()},
        inline=inline,
    )
