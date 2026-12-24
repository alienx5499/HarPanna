"""What is known about one scanned answer book, page by page, and what can be wrong with it."""

from dataclasses import dataclass
from enum import StrEnum

from .pages import Damage

NOT_READABLE = "blurred or not the right way up"
"""In words for a person: a page can be sharp and still lie on its side or upside down."""


class Fault(StrEnum):
    """The values are stored in data files, so they stay as they are."""

    MISSING = "page missing"
    REPEATED = "page repeated"
    FOREIGN = "page from another book"
    UNREADABLE = "page unreadable"

    @property
    def shown(self) -> str:
        """What a person reads."""
        return f"page {NOT_READABLE}" if self is Fault.UNREADABLE else self.value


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

    @property
    def as_published(self) -> bool:
        """Whether this is one published file, page by page, so a fault in it was not made here."""
        # shortcut: a file that lost its last pages passes too, compare the page count if such scans are made.
        return all(
            sheet == Sheet(self.sheets[0].document, page) for page, sheet in enumerate(self.sheets, start=1)
        )


@dataclass(frozen=True)
class Reading:
    """What was read at one place in a scan. None means the reader could not tell, or was not asked
    because the rules could not use the answer.
    """

    place: int
    number: int | None
    """The printed page number."""
    starts_answer: bool | None
    """The first written line starts a new answer."""
    carries_on: bool | None
    """The writing carries on from the page before. None at the first place."""
    readable: bool | None
    repeats: int | None = None
    """An earlier place whose picture is nearly the same."""
    strangeness: float | None = None
    """How far the handwriting is from the rest of the book, where 1 is usual."""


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
