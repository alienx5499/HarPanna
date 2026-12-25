from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass

from ..domain.answers import Answer
from ..domain.books import CheckedScan, Fault, Finding, Known, Scan
from ..domain.cases import Case, Verdict, judge
from ..domain.errors import CannotContinue
from ..domain.pages import Pin
from ..domain.scores import Score, Speed
from .book_check import rounds
from .preparation import pinned
from .readers import Reader


@dataclass(frozen=True)
class Outcome:
    case: Case
    picture: str
    answer: Answer
    verdict: Verdict


@dataclass(frozen=True)
class Row:
    """One line of the result table."""

    reader: str
    group: str
    score: Score
    speed: Speed


@dataclass(frozen=True)
class Tally:
    """How well one way of checking did on a set of scans."""

    caught: Mapping[Fault, Score]
    """Known faults. Right means that a person was sent to the place of the fault, whatever the reason."""
    real: Score
    """Faults that the published books already had."""
    good_books: Score
    """Right means that nothing was flagged. One flagged place makes the whole book a false alarm."""
    good_pages: int
    flagged_places: int
    """In good books."""
    faulty_pages: int
    """All pages of the scans with a planted or a real fault."""
    other_places: int
    """Flagged in those scans away from the planted and the real fault."""

    @property
    def all_caught(self) -> Score:
        """All planted faults together."""
        scores = self.caught.values()
        return Score(sum(score.right for score in scores), sum(score.wrong for score in scores), 0)


def ask_each(cases: Iterable[Case], pins: Mapping[str, Pin], reader: Reader) -> Iterator[Outcome]:
    for case in cases:
        picture = pinned(case.regions, pins).sha256
        answer = reader.ask(picture, case.question)
        yield Outcome(case, picture, answer, judge(answer.text, case.truth))


def rows(reader: str, outcomes: Sequence[Outcome]) -> list[Row]:
    groups: dict[str, list[Outcome]] = {}
    for outcome in outcomes:
        groups.setdefault(outcome.case.group, []).append(outcome)
    return [_row(reader, "all", outcomes), *(_row(reader, *group) for group in groups.items())]


def _row(reader: str, group: str, outcomes: Sequence[Outcome]) -> Row:
    pages = {(region.document, region.page) for outcome in outcomes for region in outcome.case.regions}
    seconds = tuple(outcome.answer.seconds for outcome in outcomes)
    return Row(reader, group, Score.of(o.verdict for o in outcomes), Speed(len(pages), seconds))


def measure(checked: Sequence[CheckedScan]) -> Tally:
    """Books as published give the false alarms, or real faults. All other scans have a planted fault."""
    untouched = {each.scan.sheets[0].document: each for each in checked if each.scan.as_published}
    good: list[CheckedScan] = []
    real: list[Verdict] = []
    caught: dict[Fault, list[Verdict]] = {}
    faulty_pages = other_places = 0
    for each in checked:
        scan = each.scan
        if not scan.faults:
            good.append(each)
            continue
        if scan.sheets[0].document not in untouched:
            raise CannotContinue(f"{scan.id} has no untouched scan of its book beside it to compare with.")
        verdicts, others = _judged(each, untouched[scan.sheets[0].document])
        (real if scan.as_published else caught.setdefault(scan.faults[0].fault, [])).extend(verdicts)
        faulty_pages += len(scan.sheets)
        other_places += others
    if not good:
        raise CannotContinue("There is no good book here to show how often one is wrongly flagged.")
    return Tally(
        caught={fault: Score.of(caught[fault]) for fault in Fault if fault in caught},
        real=Score.of(real),
        good_books=Score.of(Verdict.FALSE_ALARM if each.findings else Verdict.RIGHT for each in good),
        good_pages=sum(len(each.scan.sheets) for each in good),
        flagged_places=sum(len({place for f in each.findings for place in f.places}) for each in good),
        faulty_pages=faulty_pages,
        other_places=other_places,
    )


def speed(scans: Iterable[Scan], pins: Mapping[str, Pin], reader: Reader) -> Speed:
    """How long the reader took for all it is asked about the published books, doubts included."""
    books = [scan for scan in scans if scan.as_published]
    asked = [each for questions in rounds(books, pins) for each in questions(reader)]
    return Speed(sum(len(book.sheets) for book in books), tuple(reader.ask(*each).seconds for each in asked))


def _judged(each: CheckedScan, untouched: CheckedScan) -> tuple[list[Verdict], int]:
    """Whether each fault was caught, and how many places were flagged that have no fault."""
    flagged = _flagged(each)
    # A page that was flagged before the fault was planted says nothing about the planted fault.
    before = set() if each.scan.as_published else _pages(untouched)
    sheets = each.scan.sheets
    fresh = {
        place
        for finding in flagged
        for place in finding.places
        if (sheets[place - 1].document, sheets[place - 1].page) not in before
    }
    verdicts = [
        Verdict.WRONG if fresh.isdisjoint(_shows_at(fault)) else Verdict.RIGHT for fault in each.scan.faults
    ]
    # In the untouched scan the place of a page is its page number.
    document = untouched.scan.sheets[0].document
    faulty = {(document, page) for real in untouched.scan.faults for page in _shows_at(real)}
    known = {place for fault in each.scan.faults for place in _shows_at(fault)}
    return verdicts, sum(
        known.isdisjoint(finding.places) and page not in faulty for finding, page in flagged.items()
    )


def _shows_at(fault: Known) -> range:
    """A missing page has no place of its own: it shows on the last page before the gap and the next one.

    Two pages in the wrong order show at both.
    """
    return range(fault.place - (fault.fault in (Fault.MISSING, Fault.SWAPPED)), fault.place + 1)


def _flagged(checked: CheckedScan) -> dict[Finding, tuple[str, int]]:
    """The findings, each with the document and page at its place, good or damaged."""
    sheets = checked.scan.sheets
    return {f: (sheets[f.place - 1].document, sheets[f.place - 1].page) for f in checked.findings}


def _pages(checked: CheckedScan) -> set[tuple[str, int]]:
    sheets = checked.scan.sheets
    return {(sheets[p - 1].document, sheets[p - 1].page) for f in checked.findings for p in f.places}
