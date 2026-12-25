"""Applies the rules to what was read in a scan, and compares them with the printed numbers alone."""

from collections.abc import Mapping, Sequence

from ..domain.books import CheckedScan, Scan
from ..domain.checks import check, check_numbers
from ..domain.pages import Pin
from ..domain.scores import Speed
from .book_check import read_scan
from .evaluation import Tally, measure, speed
from .readers import Reader

WAYS = {"all signals": check, "page numbers only": check_numbers}


def check_scan(scan: Scan, pins: Mapping[str, Pin], reader: Reader) -> CheckedScan:
    readings = read_scan(scan, pins, reader)
    return CheckedScan(scan, readings, check(readings))


def compare_ways(
    scans: Sequence[Scan], pins: Mapping[str, Pin], reader: Reader
) -> tuple[Speed, dict[str, Tally]]:
    """How fast the reader was, and how well each way of checking does with the same readings."""
    readings = [read_scan(scan, pins, reader) for scan in scans]
    taken = speed(scans, pins, reader)
    tallies = {}
    for way, find in WAYS.items():
        pairs = zip(scans, readings, strict=True)
        tallies[way] = measure([CheckedScan(scan, read, find(read)) for scan, read in pairs])
    return taken, tallies
