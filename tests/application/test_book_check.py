import pytest

from pagereader.application.book_check import NEARLY_THE_SAME, ask_all, questions, read_scan
from pagereader.domain.answers import Answer, Question, Token
from pagereader.domain.books import Reading, Scan, Sheet
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import LOOK_HEIGHT, LOOK_WIDTH, Damage, Pin, likeness, picture_key
from pagereader.domain.questions import CARRIES_ON, NUMBER, READABLE, STARTS_ANSWER, views

BOOK = tuple(Sheet("book", page) for page in (1, 2, 3))
SCAN = Scan("book", "maths", BOOK)


def look(page: int) -> str:
    """Pages differ in how far apart their lines are."""
    return "".join(("1" if row % (page + 3) == 0 else "e") * LOOK_WIDTH for row in range(LOOK_HEIGHT))


def pins_of(*scans: Scan) -> dict[str, Pin]:
    """Each picture is pinned under its own name, so a reader in a test sees what it is asked about."""
    return {
        key: Pin(key, look(view.regions[-1].page))
        for scan in scans
        for place in views(scan)
        for view in place
        if (key := picture_key(view.regions))
    }


class Scripted:
    """Says what the test wants, or else what fits a good page."""

    identity = "scripted"

    def __init__(self, **said: tuple[str, float]) -> None:
        self.said = said
        self.usual = {NUMBER: "5", STARTS_ANSWER: "No", CARRIES_ON: "Yes. The", READABLE: "Yes"}
        self.names = {NUMBER: "number", STARTS_ANSWER: "starts", CARRIES_ON: "carries", READABLE: "readable"}

    def ask(self, picture: str, question: Question) -> Answer:
        text, sure = self.said.get(self.names[question], (self.usual[question], 0.9))
        return Answer(text, (Token(text, sure),), seconds=1, stopped=True)


def test_each_answer_lands_in_its_reading() -> None:
    assert read_scan(SCAN, pins_of(SCAN), Scripted()) == (
        Reading(1, number=5, starts_answer=False, carries_on=None, readable=True),
        Reading(2, number=5, starts_answer=False, carries_on=True, readable=True),
        Reading(3, number=5, starts_answer=False, carries_on=True, readable=True),
    )


@pytest.mark.parametrize("word", ["Yes", "No"])
def test_an_unsure_answer_is_no_proof(word: str) -> None:
    unsure = Scripted(starts=(word, 0.4), carries=(word, 0.4), readable=(word, 0.4))
    last = read_scan(SCAN, pins_of(SCAN), unsure)[-1]
    assert (last.starts_answer, last.carries_on, last.readable) == (None, None, True)


def test_a_clear_no_makes_a_page_unreadable() -> None:
    assert not read_scan(SCAN, pins_of(SCAN), Scripted(readable=("No", 0.6)))[0].readable


def test_a_repeated_page_points_to_its_first_place() -> None:
    twice = Scan("twice", "maths", (*BOOK, BOOK[1]))
    assert [r.repeats for r in read_scan(twice, pins_of(twice), Scripted())] == [None, None, None, 2]


def test_pages_with_nearly_the_same_layout_are_not_twins() -> None:
    page = look(1)
    three_more_lines = page[: 41 * LOOK_WIDTH] + "1" * 3 * LOOK_WIDTH
    assert 0.8 < likeness(page, three_more_lines) < NEARLY_THE_SAME
    pins = pins_of(SCAN)
    pins["book/1 0-1"] = Pin("one", page)
    pins["book/3 0-1"] = Pin("three", three_more_lines)
    assert [r.repeats for r in read_scan(SCAN, pins, Scripted())] == [None, None, None]


def test_a_view_in_many_scans_is_one_question() -> None:
    cut = Scan("cut", "maths", (BOOK[0], BOOK[2]))
    pins = pins_of(SCAN, cut)
    alone = questions([SCAN], pins)
    assert len(alone) == 3 * 3 + 2
    assert questions([SCAN, SCAN, cut], pins) == [*alone, ("book/1 0.5-1 + book/3 0.04-0.54", CARRIES_ON)]


def test_two_views_that_look_the_same_are_one_question() -> None:
    pins = pins_of(SCAN)
    pins["book/2 0-1"] = pins["book/1 0-1"]
    assert len(questions([SCAN], pins)) == 3 * 3 + 2 - 1


def test_a_damaged_page_is_asked_about_anew() -> None:
    blurred = Scan("blurred", "maths", (Sheet("book", 1, Damage.BLURRED), *BOOK[1:]))
    pins = pins_of(SCAN, blurred)
    # Its number, its top, the whole page, and the join with the next page.
    assert len(questions([SCAN, blurred], pins)) - len(questions([SCAN], pins)) == 4


def test_a_view_without_a_picture_stops_the_run() -> None:
    with pytest.raises(CannotContinue, match=r"book/1 0-0\.26 has no pinned picture"):
        questions([SCAN], {})


def test_one_failure_does_not_stop_the_rest() -> None:
    class Failing(Scripted):
        def ask(self, picture: str, question: Question) -> Answer:
            if picture == "bad":
                raise CannotContinue("no memory")
            return super().ask(picture, question)

    told: list[int] = []
    with pytest.raises(CannotContinue, match=r"1 of 3 failed:\n- no memory"):
        ask_all([("a", NUMBER), ("bad", NUMBER), ("b", NUMBER)], Failing(), lambda done, _: told.append(done))
    assert told == [1, 2, 3]


def test_the_time_left_follows_the_pace_so_far(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = iter([0, 4, 6, 9])
    monkeypatch.setattr("pagereader.application.book_check.monotonic", lambda: next(clock))
    left: list[float] = []
    ask_all(
        [("a", NUMBER), ("b", NUMBER), ("c", NUMBER)], Scripted(), lambda _, seconds: left.append(seconds)
    )
    assert left == [8, 3, 0]
