from collections.abc import Mapping, Sequence

from ..application.evaluation import Row, Tally
from ..domain.books import Fault
from ..domain.scores import Score, Speed

PERCENTS = (50, 75, 90, 95, 99)
SPEED = ("Seconds p50", *(f"p{percent}" for percent in PERCENTS[1:]), "Pages a minute", "Cost of 1,000 pages")
"""The seconds are for one answer. A page needs two answers, and up to two more when there is a doubt."""
HEADINGS = ("Reader", "Group", "Cases", "Right", "Wrong", "False alarms", "Right, 95% interval", *SPEED)

NOTE = """Ranges are 95% intervals. They treat all scans as independent, but several planted scans come from
each book, so the true ranges are wider.
Caught means that the right place was flagged. The kind of fault named there may differ. A page that is
also flagged in the untouched book does not count as caught.
Planted repeats and pages turned upside down are exact copies, pixel for pixel. A page that was really
scanned twice, or the wrong way round, is harder to find.
Good books are published books without a known fault. Scans with a fault hold a planted or a real one.
Places flagged there that are not part of either are counted as other places."""


def cells(row: Row, price_per_hour: float | None) -> list[str]:
    low, high = row.score.interval
    return [
        row.reader,
        row.group,
        *(str(n) for n in (row.score.total, row.score.right, row.score.wrong, row.score.false_alarms)),
        f"{low:.1%} to {high:.1%}",
        *_speed_cells(row.speed, price_per_hour),
    ]


def _speed_cells(speed: Speed, price_per_hour: float | None) -> list[str]:
    cost = "no price given"
    if price_per_hour is not None:
        cost = f"{speed.cost_per_1000_pages(price_per_hour):.2f}"
    return [
        *(f"{speed.percentile(percent):.2f}" for percent in PERCENTS),
        f"{speed.pages_per_minute:.1f}",
        cost,
    ]


def as_text(rows: Sequence[Row], price_per_hour: float | None) -> str:
    return _aligned([HEADINGS, *(cells(row, price_per_hour) for row in rows)])


def speeds_as_text(speeds: Mapping[str, Speed], price_per_hour: float | None) -> str:
    """One line for each reader, for all it was asked about the published books."""
    lines = [
        [name, str(speed.pages), str(len(speed.seconds)), *_speed_cells(speed, price_per_hour)]
        for name, speed in speeds.items()
    ]
    return _aligned([("Reader", "Pages", "Answers", *SPEED), *lines])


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
        "Other places flagged in scans with a fault",
        "Longest stretch of places in one finding",
    )
    columns = [[*heading, *_tally_cells(tally, faults)] for heading, tally in tallies.items()]
    return _aligned(list(zip(names, *columns, strict=True))) + f"\n\n{NOTE}"


def _tally_cells(tally: Tally, faults: Sequence[Fault]) -> list[str]:
    books = tally.good_books
    passed_low, passed_high = books.interval
    return [
        *(_caught(tally.caught[fault]) for fault in faults),
        _caught(tally.all_caught),
        _caught(tally.real) if tally.real.total else "none in this set",
        _share(books.false_alarms, books.total, 1 - passed_high, 1 - passed_low),
        _rate(tally.flagged_places, tally.good_pages),
        _rate(tally.other_places, tally.faulty_pages) if tally.faulty_pages else "none in this set",
        str(tally.longest_stretch),
    ]


def _caught(score: Score) -> str:
    return _share(score.right, score.total, *score.interval)


def _share(count: int, total: int, low: float, high: float) -> str:
    return f"{count} of {total}, {low:.0%} to {high:.0%}"


def _rate(places: int, pages: int) -> str:
    return f"{places} of {pages}, {100 * places / pages:.1f} per 100"


def _aligned(lines: Sequence[Sequence[str]]) -> str:
    widths = [max(map(len, column)) for column in zip(*lines, strict=True)]
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(line, widths, strict=True)).rstrip()
        for line in lines
    )
