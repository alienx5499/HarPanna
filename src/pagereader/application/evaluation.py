from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass

from ..domain.answers import Answer
from ..domain.books import CheckedScan, Fault, Finding, Planted, Scan, Sheet
from ..domain.cases import Case, Verdict, judge
from ..domain.errors import CannotContinue
from ..domain.pages import Pin, Region, picture_key
from ..domain.scores import Score, Speed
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
    """Planted faults. Right means that a person was sent to the place of the fault."""
    real: Score
    """Faults that the published books already had."""
    good_books: Score
    """Right means that nothing was flagged. One flagged place makes the whole book a false alarm."""
    good_pages: int
    flagged_places: int

    @property
    def all_caught(self) -> Score:
        """All planted faults together."""
        scores = self.caught.values()
        return Score(sum(score.right for score in scores), sum(score.wrong for score in scores), 0)

    @property
    def flagged_per_100_pages(self) -> float:
        return 100 * self.flagged_places / self.good_pages


def pinned(regions: Sequence[Region], pins: Mapping[str, Pin]) -> Pin:
    key = picture_key(regions)
    if key not in pins:
        raise CannotContinue(f"{key} has no pinned picture. Run `fetch` on this set first.")
    return pins[key]


def ask_each(cases: Iterable[Case], pins: Mapping[str, Pin], reader: Reader) -> Iterator[Outcome]:
    for case in cases:
        picture = pinned(case.regions, pins).sha256
        answer = reader.ask(picture, case.question)
        yield Outcome(case, picture, answer, judge(answer.text, case.truth))


def rows(reader: str, outcomes: Sequence[Outcome]) -> list[Row]:
    groups: dict[str, list[Outcome]] = {"all": list(outcomes)}
    for outcome in outcomes:
        groups.setdefault(outcome.case.group, []).append(outcome)
    return [_row(reader, group, members) for group, members in groups.items()]


def _row(reader: str, group: str, outcomes: Sequence[Outcome]) -> Row:
    pages = {(region.document, region.page) for outcome in outcomes for region in outcome.case.regions}
    seconds = tuple(outcome.answer.seconds for outcome in outcomes)
    return Row(reader, group, Score.of(o.verdict for o in outcomes), Speed(len(pages), seconds))


def measure(checked: Sequence[CheckedScan]) -> Tally:
    """Books as published give the false alarms, or a real fault. All other scans have a planted fault."""
    good: list[CheckedScan] = []
    real: list[Verdict] = []
    caught: dict[Fault, list[Verdict]] = {}
    for each in checked:
        if each.scan.planted is None:
            good.append(each)
            continue
        found = real if _as_published(each.scan) else caught.setdefault(each.scan.planted.fault, [])
        found.append(_verdict(each.scan.planted, each.findings))
    if not good:
        raise CannotContinue("There is no good book here to show how often one is wrongly flagged.")
    return Tally(
        caught={fault: Score.of(caught[fault]) for fault in Fault if fault in caught},
        real=Score.of(real),
        good_books=Score.of(Verdict.FALSE_ALARM if each.findings else Verdict.RIGHT for each in good),
        good_pages=sum(len(each.scan.sheets) for each in good),
        flagged_places=sum(len({finding.place for finding in each.findings}) for each in good),
    )


def _as_published(scan: Scan) -> bool:
    document = scan.sheets[0].document
    return scan.sheets == tuple(Sheet(document, page) for page in range(1, len(scan.sheets) + 1))


def _verdict(planted: Planted, findings: Iterable[Finding]) -> Verdict:
    # A missing page has no place of its own: it shows on either side of the gap.
    reach = 1 if planted.fault is Fault.MISSING else 0
    near = any(abs(finding.place - planted.place) <= reach for finding in findings)
    return Verdict.RIGHT if near else Verdict.WRONG
