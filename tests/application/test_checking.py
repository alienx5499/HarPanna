from dataclasses import replace

from pagereader.application.checking import check_scan, compare_ways
from pagereader.domain.answers import Question
from pagereader.domain.books import Fault, Known, Scan, Sheet
from pagereader.domain.pages import Damage
from pagereader.domain.questions import KIND, NUMBER
from tests.stand_ins import StandIn, pins_of

BOOK = Scan("book", "maths", tuple(Sheet("book", page) for page in range(1, 6)))
SHORT = replace(
    BOOK, id="short", sheets=(*BOOK.sheets[:2], *BOOK.sheets[3:]), faults=(Known(Fault.MISSING, 3),)
)
BLURRED = replace(
    BOOK,
    id="blurred",
    sheets=(*BOOK.sheets[:2], Sheet("book", 3, Damage.BLURRED), *BOOK.sheets[3:]),
    faults=(Known(Fault.UNREADABLE, 3),),
)


def truth(picture: str, question: Question) -> str:
    """The pictures are named by what they show, like `book_3 0-1 blurred`."""
    if question == NUMBER:
        return str(int(picture.removeprefix("book_")[0]) + 2)
    return "writing" if question == KIND else "No" if Damage.BLURRED in picture else "Yes"


def test_a_checked_scan_has_its_readings_and_what_they_show() -> None:
    checked = check_scan(SHORT, pins_of(SHORT), StandIn(truth))
    assert [reading.number for reading in checked.readings] == [3, 4, 6, 7]
    assert [(finding.place, finding.fault) for finding in checked.findings] == [(3, Fault.MISSING)]


def test_only_all_signals_together_show_a_blurred_page() -> None:
    scans = [BOOK, SHORT, BLURRED]
    speed, tallies = compare_ways(scans, pins_of(*scans), StandIn(truth))
    caught = {way: {fault: score.right for fault, score in t.caught.items()} for way, t in tallies.items()}
    assert caught == {
        "all signals": {Fault.MISSING: 1, Fault.UNREADABLE: 1},
        "page numbers only": {Fault.MISSING: 1, Fault.UNREADABLE: 0},
    }
    assert (speed.pages, len(speed.seconds)) == (5, 5 * 2)
