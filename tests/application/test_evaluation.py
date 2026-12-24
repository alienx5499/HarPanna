import pytest

from pagereader.application.evaluation import ask_each, measure, rows
from pagereader.domain.answers import Answer, Question, Token
from pagereader.domain.books import CheckedScan, Fault, Finding, Planted, Scan, Sheet
from pagereader.domain.cases import NOTHING, Case, Source, Verdict
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Pin, Region


class Always:
    """A reader that gives the same answer to everything."""

    identity = "always 7"

    def ask(self, picture: str, question: Question) -> Answer:
        return Answer(f"7{question.text}{picture}"[:1], (Token("7", 0.9),), seconds=2.0, stopped=True)


def case(name: str, group: str, page: int, truth: str) -> Case:
    return Case(name, group, (Region(group, page),), Question("Which page?", 12), truth, Source.EYE)


CASES = [case("a", "maths", 1, "7"), case("b", "maths", 1, "8"), case("c", "history", 1, NOTHING)]
PINS = {"maths/1 0-1": Pin("hash-m", ""), "history/1 0-1": Pin("hash-h", "")}


def test_each_case_is_asked_and_judged() -> None:
    outcomes = list(ask_each(CASES, PINS, Always()))
    assert [o.verdict for o in outcomes] == [Verdict.RIGHT, Verdict.WRONG, Verdict.FALSE_ALARM]
    assert [o.picture for o in outcomes] == ["hash-m", "hash-m", "hash-h"]


def test_a_case_without_a_picture_stops_the_run() -> None:
    with pytest.raises(CannotContinue, match=r"history/1 0-1 has no pinned picture.*fetch"):
        list(ask_each(CASES, {"maths/1 0-1": PINS["maths/1 0-1"]}, Always()))


def test_rows_give_the_whole_set_first_and_then_each_group() -> None:
    whole, maths, history = rows("always", list(ask_each(CASES, PINS, Always())))
    assert (whole.group, whole.score.total, whole.score.right) == ("all", 3, 1)
    assert (maths.group, maths.score.right, maths.score.wrong) == ("maths", 1, 1)
    assert (history.group, history.score.false_alarms) == ("history", 1)
    # Two questions about one page cost the time of both.
    assert (maths.speed.pages, maths.speed.pages_per_minute) == (1, 15)
    assert whole.speed.pages == 2


def checked(fault: Fault | None, place: int, *flagged: int, published: bool = False) -> CheckedScan:
    planted = Planted(fault, place) if fault else None
    pages = range(1, 11) if published or not fault else range(2, 12)
    scan = Scan("scan", "maths", tuple(Sheet("book", page) for page in pages), planted)
    return CheckedScan(scan, (), tuple(Finding(place, Fault.FOREIGN, "why") for place in flagged))


@pytest.mark.parametrize(
    ("fault", "flagged", "caught"),
    [
        (Fault.REPEATED, (5,), True),
        (Fault.REPEATED, (2, 5), True),
        (Fault.REPEATED, (4, 6), False),
        (Fault.REPEATED, (), False),
        (Fault.MISSING, (4,), True),
        (Fault.MISSING, (6,), True),
        (Fault.MISSING, (3, 7), False),
    ],
)
def test_a_fault_is_caught_at_its_place(fault: Fault, flagged: tuple[int, ...], caught: bool) -> None:
    tally = measure([checked(None, 0), checked(fault, 5, *flagged)])
    assert (tally.caught[fault].right, tally.caught[fault].wrong) == (caught, not caught)


def test_false_alarms_count_books_and_places() -> None:
    planted = [checked(Fault.MISSING, 5, 5), checked(Fault.FOREIGN, 5), checked(Fault.FOREIGN, 5, 5)]
    tally = measure([checked(None, 0), checked(None, 0, 3, 3, 8), *planted])
    assert (tally.good_books.right, tally.good_books.false_alarms) == (1, 1)
    assert (tally.good_pages, tally.flagged_places, tally.flagged_per_100_pages) == (20, 2, 10)
    assert (tally.all_caught.right, tally.all_caught.wrong) == (2, 1)
    assert list(tally.caught) == [Fault.MISSING, Fault.FOREIGN]


def test_a_real_fault_is_counted_apart_from_planted_ones_and_good_books() -> None:
    real = [checked(Fault.REPEATED, 5, 5, published=True), checked(Fault.MISSING, 9, 2, published=True)]
    # The planted scan of such a book still has the real fault, here at place 9. Finding it is no false alarm.
    tally = measure([checked(None, 0), checked(Fault.MISSING, 5, 5, 9), *real])
    assert (tally.real.right, tally.real.wrong) == (1, 1)
    assert (tally.all_caught.total, tally.good_books.total, tally.flagged_places) == (1, 1, 0)


def test_a_set_without_good_books_is_refused() -> None:
    with pytest.raises(CannotContinue, match="no good book"):
        measure([checked(Fault.MISSING, 5)])
