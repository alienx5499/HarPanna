from io import StringIO
from itertools import pairwise

import pytest
from rich.console import Console

from pagereader.adapters.book_panel import Mark, marks, panel
from pagereader.application.book_check import Seen
from pagereader.domain.books import Fault, Finding

READ = [
    Seen(1, None, waits=False),
    Seen(2, 3, waits=False),
    Seen(3, 4, waits=True),
    Seen(4, None, waits=True),
]


def drawn(pages: list[Seen], findings: tuple[Finding, ...] | None = None, wide: int = 87) -> list[str]:
    console = Console(file=StringIO(), width=wide, record=True)
    console.print(panel("accounts", pages, findings, ["Hold this book."], wide))
    return console.export_text().splitlines()


def test_the_first_place_that_waits_is_the_one_being_read() -> None:
    assert marks(READ, None) == [Mark.READ, Mark.READ, Mark.NOW, Mark.WAITS]


def test_at_the_end_every_place_of_a_finding_is_marked() -> None:
    pages = [Seen(place, place, waits=False) for place in range(1, 6)]
    findings = (Finding(4, Fault.MISSING, "Why.", since=3),)
    assert marks(pages, findings) == [Mark.FINE, Mark.FINE, Mark.LOOK, Mark.LOOK, Mark.FINE]


def test_each_box_has_its_place_and_the_number_that_was_read() -> None:
    lines = drawn(READ)
    top, below = next((a, b) for a, b in pairwise(lines) if a.strip("│ ").startswith("1"))
    assert top.strip("│ ").split() == ["1", "2", "3", "4"]
    assert below.strip("│ ").split() == ["-", "3", "4", "·"]


def test_a_marked_place_can_be_told_without_colours() -> None:
    text = "\n".join(
        drawn([Seen(1, 3, waits=False), Seen(2, 5, waits=False)], (Finding(2, Fault.MISSING, "Why."),))
    )
    assert "!2" in text
    assert "!1" not in text


@pytest.mark.parametrize("wide", [40, 80, 200])
def test_the_boxes_of_a_long_book_stay_inside_the_window(wide: int) -> None:
    pages = [Seen(place, 99, waits=False) for place in range(1, 100)]
    lines = drawn(pages, wide=wide)
    assert {len(line) for line in lines if line} == {wide}
    assert sum(line.count("99") for line in lines) == 99 + 2
