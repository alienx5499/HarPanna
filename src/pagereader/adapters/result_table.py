from collections.abc import Mapping, Sequence

from ..application.evaluation import Row, Tally
from ..domain.books import Fault
from ..domain.scores import Score

HEADINGS = (
    "Reader",
    "Group",
    "Cases",
    "Right",
    "Wrong",
    "False alarms",
    "Right, 95% interval",
    "Seconds p50",
    "Seconds p95",
    "Pages a minute",
    "Cost of 1,000 pages",
)

NOTE = """Ranges are 95% intervals.
Planted repeats are exact copies, pixel for pixel. A page that was really scanned twice is harder to find.
Good books are published books without a known fault. Only they are counted for false alarms."""


def cells(row: Row, price_per_hour: float | None) -> list[str]:
    low, high = row.score.interval
    cost = "no price given"
    if price_per_hour is not None:
        cost = f"{row.speed.cost_per_1000_pages(price_per_hour):.2f}"
    return [
        row.reader,
        row.group,
        *(str(n) for n in (row.score.total, row.score.right, row.score.wrong, row.score.false_alarms)),
        f"{low:.1%} to {high:.1%}",
        *(f"{row.speed.percentile(percent):.2f}" for percent in (50, 95)),
        f"{row.speed.pages_per_minute:.1f}",
        cost,
    ]


def as_text(rows: Sequence[Row], price_per_hour: float | None) -> str:
    return _aligned([HEADINGS, *(cells(row, price_per_hour) for row in rows)])


def tallies_as_text(tallies: Mapping[tuple[str, str], Tally]) -> str:
    """One column for each reader and way of checking, so the ways stand side by side."""
    faults = [fault for fault in Fault if any(fault in tally.caught for tally in tallies.values())]
    names = (
        "Reader",
        "Checked by",
        *(f"Planted and caught: {fault}" for fault in faults),
        "Planted and caught: all",
        "Real faults caught",
        "Good books wrongly flagged",
        "Pages flagged in good books",
    )
    columns = [[*heading, *_tally_cells(tally, faults)] for heading, tally in tallies.items()]
    return _aligned(list(zip(names, *columns, strict=True))) + f"\n\n{NOTE}"


def _tally_cells(tally: Tally, faults: Sequence[Fault]) -> list[str]:
    books, flagged = tally.good_books, tally.flagged_places
    passed_low, passed_high = books.interval
    return [
        *(_caught(tally.caught[fault]) for fault in faults),
        _caught(tally.all_caught),
        _caught(tally.real) if tally.real.total else "none in this set",
        _share(books.false_alarms, books.total, 1 - passed_high, 1 - passed_low),
        f"{flagged} of {tally.good_pages}, {tally.flagged_per_100_pages:.1f} per 100",
    ]


def _caught(score: Score) -> str:
    return _share(score.right, score.total, *score.interval)


def _share(count: int, total: int, low: float, high: float) -> str:
    return f"{count} of {total}, {low:.0%} to {high:.0%}"


def _aligned(lines: Sequence[Sequence[str]]) -> str:
    widths = [max(map(len, column)) for column in zip(*lines, strict=True)]
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(line, widths, strict=True)).rstrip()
        for line in lines
    )
