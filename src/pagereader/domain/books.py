"""What is known about one scanned answer book, page by page, and what can be wrong with it."""

from dataclasses import dataclass
from enum import StrEnum

from .pages import Damage


class Fault(StrEnum):
    MISSING = "page missing"
    REPEATED = "page repeated"
    FOREIGN = "page from another book"
    UNREADABLE = "page unreadable"


@dataclass(frozen=True)
class Sheet:
    """One page of a scan: which page of which published document it really is."""

    document: str
    page: int
    damage: Damage | None = None


@dataclass(frozen=True)
class Planted:
    """A known fault, planted by a script or already in the published book, and the place where it shows."""

    fault: Fault
    place: int


@dataclass(frozen=True)
class Scan:
    """A book as it came off the scanner. Places count from 1. `planted` is None without a known fault."""

    id: str
    group: str
    sheets: tuple[Sheet, ...]
    planted: Planted | None = None


@dataclass(frozen=True)
class Reading:
    """What was read at one place in a scan. None means the reader could not tell."""

    place: int
    number: int | None
    """The printed page number."""
    starts_answer: bool | None
    """The first written line starts a new answer."""
    carries_on: bool | None
    """The writing carries on from the page before. None at the first place."""
    readable: bool
    repeats: int | None = None
    """An earlier place whose picture is nearly the same."""


@dataclass(frozen=True)
class Finding:
    """A place that a person should look at, and why."""

    place: int
    fault: Fault
    reason: str


@dataclass(frozen=True)
class CheckedScan:
    """A scan with what was read in it and what a person should look at."""

    scan: Scan
    readings: tuple[Reading, ...]
    findings: tuple[Finding, ...]
