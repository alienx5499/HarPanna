"""What is known about one scanned answer book, page by page, and what can be wrong with it."""

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property

from .errors import CannotContinue
from .pages import Damage

NOT_READABLE = "blurred or not the right way up"
"""Names both, because a sharp page can still lie on its side or upside down."""


ANOTHER_HAND = 1.6
"""Above this many times the usual distance, the page counts as written by someone else. Low on purpose: a
wrong flag costs a person one look, a page of another student that nobody sees costs marks."""


class Fault(StrEnum):
    """The values are stored in data files, so they stay as they are."""

    MISSING = "page missing"
    REPEATED = "page repeated"
    FOREIGN = "page from another book"
    UNREADABLE = "page unreadable"
    SWAPPED = "pages in the wrong order"

    @property
    def shown(self) -> str:
        """What a person reads."""
        return {
            Fault.MISSING: "a page is missing here",
            Fault.REPEATED: "repeated",
            Fault.FOREIGN: "from another book",
            Fault.UNREADABLE: NOT_READABLE,
            Fault.SWAPPED: "in the wrong order",
        }[self]


@dataclass(frozen=True)
class Sheet:
    """One page of a scan: which page of which published document it really is."""

    document: str
    page: int
    damage: Damage | None = None


@dataclass(frozen=True)
class Known:
    """A known fault, planted by a script or already in the published book, and the place where it shows."""

    fault: Fault
    place: int


@dataclass(frozen=True)
class Scan:
    """A book as it came off the scanner. Places count from 1. A good book has no known fault."""

    id: str
    group: str
    sheets: tuple[Sheet, ...]
    faults: tuple[Known, ...] = ()

    def __post_init__(self) -> None:
        if not self.sheets:
            raise CannotContinue(f"{self.id} has no pages. Scan the book again or leave it out.")

    @cached_property
    def as_published(self) -> bool:
        """Whether this is one published file, page by page, so a fault in it was not made here."""
        # shortcut: a file that lost its last pages passes too, compare the page count if such scans are made.
        return all(
            sheet == Sheet(self.sheets[0].document, page) for page, sheet in enumerate(self.sheets, start=1)
        )


@dataclass(frozen=True)
class Reading:
    """What was read at one place in a scan. None: the reader could not tell, or nothing is there."""

    place: int
    number: int | None
    """The printed page number."""
    readable: bool | None
    repeats: int | None = None
    """An earlier place whose picture is nearly the same."""
    strangeness: float | None = None
    """How far the handwriting is from the rest of the book, where 1 is usual."""
    sharp: bool = False
    """The scan is in focus. Measured, not asked."""
    unmarked: bool = False
    """Nothing on it darkens the paper around it. Measured, not asked."""
    no_answer: bool = False
    """It was called unreadable, and then a map, a graph sheet or empty. So are some blurred pages."""
    may_be_empty: bool = False
    """It was called unreadable, and the reader was not sure what is on it. Perhaps nothing is."""
    empty: bool = False
    """It was called unreadable, and then empty. A blurred page of writing often is, a turned one never."""
    is_map: bool = False
    is_graph: bool = False
    """It was called unreadable, and then a map or a graph. Both are loose sheets, laid between the pages."""
    number_from_below: int | None = None
    """The page number seen after a half turn of the page, when none was seen before."""

    @property
    def in_another_hand(self) -> bool:
        return (self.strangeness or 0) > ANOTHER_HAND

    @property
    def may_be_uncounted(self) -> bool:
        """An empty page, a map or a cover: it often has no page number. A written page always counts."""
        return self.no_answer or self.strangeness is None or self.in_another_hand

    @property
    def has_nothing(self) -> bool:
        """Empty paper, or called empty."""
        return self.empty or self.strangeness is None

    @property
    def is_loose_map(self) -> bool:
        """A map sheet that the printed numbers leave out. A blurred page may only look like a map."""
        return self.number is None and self.is_map and self.sharp


@dataclass(frozen=True)
class Finding:
    """A place that a person should look at, and why."""

    place: int
    fault: Fault
    reason: str
    since: int | None = None
    """The first place of a stretch, when nobody can say at which of its pages the fault is."""

    @property
    def places(self) -> range:
        return range(self.since or self.place, self.place + 1)

    @property
    def where(self) -> str:
        """What a person reads: pages as the file has them, counted from the first one."""
        first = self.places[0]
        return f"page {first}" if first == self.place else f"pages {first} to {self.place}"


@dataclass(frozen=True)
class CheckedScan:
    """A scan with what was read in it and what a person should look at."""

    scan: Scan
    readings: tuple[Reading, ...]
    findings: tuple[Finding, ...]

    @property
    def flagged(self) -> set[int]:
        """Every place that a finding is about."""
        return {place for finding in self.findings for place in finding.places}
