from dataclasses import replace

import pytest

from pagereader.application.evaluation import ask_each, case_rounds, measure, rows, speed
from pagereader.domain.answers import Answer, Question, Token
from pagereader.domain.books import CheckedScan, Fault, Finding, Known, Scan, Sheet
from pagereader.domain.cases import NOTHING, Case, Source, Verdict
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Damage, Pin, Region
from tests.stand_ins import pins_of


class Always:
    """A reader that gives the same answer to everything."""

    identity = "always 7"

    def ask(self, picture: str, question: Question) -> Answer:
        return Answer(f"7{question.text}{picture}"[:1], (Token("7", 0.9),), seconds=2.0, stopped=True)


def case(name: str, group: str, page: int, truth: str) -> Case:
    return Case(name, group, (Region(group, page),), Question("Which page?", 12), truth, Source.LABEL)


CASES = [case("a", "maths", 1, "7"), case("b", "maths", 1, "8"), case("c", "history", 1, NOTHING)]
PINS = {"maths/1 0-1": Pin("hash-m", ""), "history/1 0-1": Pin("hash-h", "")}


def test_each_case_is_asked_and_judged() -> None:
    outcomes = list(ask_each(CASES, PINS, Always()))
    assert [o.verdict for o in outcomes] == [Verdict.RIGHT, Verdict.WRONG, Verdict.FALSE_ALARM]
    assert [o.picture for o in outcomes] == ["hash-m", "hash-m", "hash-h"]


def test_cases_with_the_same_picture_and_question_are_asked_once() -> None:
    question = Question("Which page?", 12)
    assert [wanted(Always()) for wanted in case_rounds(CASES, PINS)] == [
        [("hash-m", question), ("hash-h", question)]
    ]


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


def test_a_group_named_all_is_not_counted_twice() -> None:
    found = rows("always", list(ask_each([case("a", "all", 1, "7")], {"all/1 0-1": Pin("h", "")}, Always())))
    assert [(row.group, row.score.total) for row in found] == [("all", 1), ("all", 1)]


def test_the_speed_is_that_of_the_published_books_with_every_doubt() -> None:
    """The answer to everything is 7, so no page is called unreadable and no number is missing."""
    book = Scan("book", "maths", (Sheet("book", 1), Sheet("book", 2)))
    turned = replace(book, id="turned", sheets=(Sheet("book", 1), Sheet("book", 2, Damage.TURNED)))
    timed = speed([book, turned], pins_of(book, turned), Always())
    assert (timed.pages, timed.seconds) == (2, (2.0,) * 4)


def checked(
    fault: Fault | None, place: int, *flagged: int, published: bool = False, document: str = "book"
) -> CheckedScan:
    """A book of ten pages. Unless it is `published`, a fault takes out the page at its place."""
    faults = (Known(fault, place),) if fault else ()
    pages = (page for page in range(1, 11) if published or not fault or page != place)
    scan = Scan("scan", "maths", tuple(Sheet(document, page) for page in pages), faults)
    return CheckedScan(scan, (), tuple(Finding(place, Fault.FOREIGN, "why") for place in flagged))


@pytest.mark.parametrize(
    ("fault", "flagged", "caught"),
    [
        (Fault.REPEATED, (5,), True),
        (Fault.REPEATED, (2, 5), True),
        (Fault.REPEATED, (4, 6), False),
        (Fault.REPEATED, (), False),
        (Fault.MISSING, (4,), True),
        (Fault.MISSING, (5,), True),
        (Fault.MISSING, (6,), False),
        (Fault.MISSING, (3, 7), False),
    ],
)
def test_a_fault_is_caught_at_its_place(fault: Fault, flagged: tuple[int, ...], caught: bool) -> None:
    tally = measure([checked(None, 0), checked(fault, 5, *flagged)])
    assert (tally.caught[fault].right, tally.caught[fault].wrong) == (caught, not caught)


@pytest.mark.parametrize(("flagged", "caught"), [((5,), False), ((4,), True), ((4, 5), True)])
def test_a_flag_that_the_untouched_book_has_too_catches_nothing(
    flagged: tuple[int, ...], caught: bool
) -> None:
    # Page 6 is flagged at place 6 of the untouched book. Without page 5 it is at place 5.
    tally = measure([checked(None, 0, 6), checked(Fault.MISSING, 5, *flagged)])
    assert tally.all_caught.right == caught
    assert tally.other_places == 0


def test_a_gap_is_caught_anywhere_in_the_stretch_that_is_named() -> None:
    good, short = checked(None, 0), checked(Fault.MISSING, 5)
    for since, caught, others in ((4, 1, 0), (5, 1, 0), (6, 0, 3)):
        found = replace(short, findings=(Finding(8, Fault.MISSING, "why", since),))
        tally = measure([good, found])
        assert (tally.all_caught.right, tally.other_places) == (caught, others)
    assert (tally.longest_stretch, measure([good]).longest_stretch) == (3, 0)
    assert measure([good, replace(good, findings=found.findings)]).flagged_places == 3


def test_a_wider_stretch_around_an_old_flag_catches_nothing() -> None:
    # Page 6 was flagged before. Without page 5 the same finding names page 6 only together with page 7.
    old, short = checked(None, 0, 6), checked(Fault.MISSING, 5)
    found = replace(short, findings=(Finding(6, Fault.MISSING, "why", 5),))
    assert measure([old, found]).all_caught.right == 0


def test_a_page_that_was_flagged_before_it_was_blurred_is_not_caught() -> None:
    good = checked(None, 0, 5)
    sheets = (*good.scan.sheets[:4], Sheet("book", 5, Damage.BLURRED), *good.scan.sheets[5:])
    blurred = Scan("blurred", "maths", sheets, (Known(Fault.UNREADABLE, 5),))
    assert measure([good, CheckedScan(blurred, (), good.findings)]).all_caught.right == 0


def test_false_alarms_count_books_and_places() -> None:
    planted = [checked(Fault.MISSING, 5, 5), checked(Fault.FOREIGN, 5), checked(Fault.FOREIGN, 5, 5)]
    tally = measure([checked(None, 0), checked(None, 0, 3, 3, 8, document="other"), *planted])
    assert (tally.good_books.right, tally.good_books.false_alarms) == (1, 1)
    assert (tally.good_pages, tally.flagged_places) == (20, 2)
    assert (tally.all_caught.right, tally.all_caught.wrong) == (2, 1)
    assert list(tally.caught) == [Fault.MISSING, Fault.FOREIGN]


def test_a_real_fault_is_counted_apart_from_planted_ones_and_good_books() -> None:
    good = checked(None, 0, document="good")
    real = [
        checked(Fault.REPEATED, 9, 9, published=True),
        checked(Fault.MISSING, 9, 2, published=True, document="other"),
    ]
    tally = measure([good, checked(Fault.MISSING, 5, 5, 8), *real])
    assert (tally.real.right, tally.real.wrong) == (1, 1)
    assert (tally.all_caught.total, tally.good_books.total, tally.flagged_places) == (1, 1, 0)


def test_flags_away_from_the_fault_are_counted_in_every_scan_with_a_fault() -> None:
    good = checked(None, 0, document="good")
    real = checked(Fault.REPEATED, 9, 2, 9, published=True)
    # The planted scan still has the real fault, now at place 8. Finding it again is no false alarm.
    planted = checked(Fault.MISSING, 5, 2, 4, 5, 7, 7, 8)
    tally = measure([good, real, planted])
    assert (tally.other_places, tally.faulty_pages) == (1 + 2, 10 + 9)


def test_each_real_fault_of_a_book_is_counted() -> None:
    first = checked(Fault.REPEATED, 3, 3, 9, published=True)
    known = (*first.scan.faults, Known(Fault.MISSING, 6), Known(Fault.SWAPPED, 10))
    both = replace(first, scan=replace(first.scan, faults=known))
    tally = measure([checked(None, 0, document="good"), both])
    # Place 9 is the first of the two pages that are in the wrong order.
    assert (tally.real.right, tally.real.wrong, tally.other_places) == (2, 1, 0)


def test_a_scan_without_pages_is_refused() -> None:
    with pytest.raises(CannotContinue, match="book has no pages"):
        Scan("book", "maths", ())


def test_a_set_without_good_books_is_refused() -> None:
    with pytest.raises(CannotContinue, match="no good book"):
        measure([checked(Fault.MISSING, 5, published=True)])


def test_a_planted_scan_without_its_untouched_book_is_refused() -> None:
    with pytest.raises(CannotContinue, match="scan needs the unchanged scan"):
        measure([checked(None, 0, document="good"), checked(Fault.MISSING, 5)])
