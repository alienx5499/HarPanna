"""The three tabs with the result."""

import re
from dataclasses import replace

import pytest
from textual.pilot import Pilot

from pagereader.adapters.terminal.line import LOW_WIDE_PEG
from pagereader.adapters.terminal.verdict import ROOM
from pagereader.domain.books import Fault, Finding
from tests.adapters.terminal.on_screen import book_of, look, press, readings_of, text

PAGES = readings_of(12)
PAGES[7] = replace(PAGES[7], repeats=2)
FINDINGS = (
    Finding(5, Fault.UNREADABLE, "The scan is [blurred]."),
    Finding(8, Fault.REPEATED, "It is there twice."),
    Finding(11, Fault.FOREIGN, "Another hand."),
)
HELD = book_of(PAGES, *FINDINGS)


def selected(shown: str) -> list[str]:
    """The rows with the bar at their left."""
    return [" ".join(line.split()[1:]) for line in shown.splitlines() if line.strip().startswith("▌ ")]


def test_the_findings_come_first_and_each_shows_its_reason_and_its_pages() -> None:
    async def act(pilot: Pilot[object]) -> None:
        shown = text(pilot.app)
        assert "Hold this book\n" in shown
        assert "3 of 12 pages to look at\n" in shown
        assert selected(shown) == ["5 Blurred or not the right way up"]
        assert "The scan is [blurred]." in shown
        assert "pictures [4, 5] look at [5]" in shown
        for keys, reason, pages in [
            (["down"], "It is there twice.", "pictures [2, 8] look at [8]"),
            (["j"], "Another hand.", "pictures [10, 11] look at [11]"),
            (["up", "k"], "The scan is [blurred].", "pictures [4, 5] look at [5]"),
        ]:
            shown = await press(pilot, *keys)
            assert reason in shown
            assert pages in shown

    look(HELD, act)


def test_a_finding_and_a_tab_can_be_clicked() -> None:
    async def act(pilot: Pilot[object]) -> None:
        rows = text(pilot.app).splitlines()
        row = next(at for at, line in enumerate(rows) if "11   From" in line)
        await pilot.click(offset=(8, row))
        await pilot.pause()
        assert selected(text(pilot.app)) == ["11 From another book"]
        tabs = next(at for at, line in enumerate(rows) if "2 Pages" in line)
        await pilot.click(offset=(rows[tabs].index("Pages"), tabs))
        await pilot.pause()
        assert "Printed number  101" in text(pilot.app)

    look(HELD, act)


def test_the_tabs_go_round_by_keys_and_keep_what_was_selected() -> None:
    result, pages, read = "Hold this book", "Printed number", "Handwriting: 1 is usual"

    async def act(pilot: Pilot[object]) -> None:
        await press(pilot, "down")
        for key, there in [
            ("tab", pages),
            ("tab", read),
            ("tab", result),
            ("shift+tab", read),
            ("2", pages),
            ("escape", result),
            ("3", read),
            ("1", result),
        ]:
            shown = await press(pilot, key)
            assert [each in shown for each in (result, pages, read)].count(True) == 1
            assert there in shown
        assert selected(shown) == ["8 Repeated"]

    look(HELD, act)


def test_a_page_is_chosen_with_the_arrows_or_the_mouse() -> None:
    async def act(pilot: Pilot[object]) -> None:
        assert "pictures [1] look at []" in await press(pilot, "2")
        assert "Printed number  103" in await press(pilot, "right", "right")
        assert "Printed number  101" in await press(pilot, "left", "left", "left")
        assert "Printed number  112" in await press(pilot, "end")
        assert "Printed number  101" in await press(pilot, "home")
        below = await press(pilot, "down")
        assert "Printed number  101" not in below
        assert "Printed number  101" in await press(pilot, "k")
        shown = await press(pilot, "right", "right", "right", "right")
        assert "Blurred or not the right way up. The scan is [blurred]." in " ".join(shown.split())
        rows = shown.splitlines()
        row = next(at for at, line in enumerate(rows) if "108" in line)
        await pilot.click(offset=(rows[row].index("108"), row))
        await pilot.pause()
        assert "Looks the same as  Page 2" in text(pilot.app)
        assert "pictures [8] look at [8]" in text(pilot.app)

    look(HELD, act, size=(80, 32))


def test_a_page_to_look_at_has_wide_pegs_on_its_sheet() -> None:
    async def act(pilot: Pilot[object]) -> None:
        shown = await press(pilot, "2")
        assert re.findall(f"{LOW_WIDE_PEG}─* (\\d+) ─*{LOW_WIDE_PEG}", shown) == ["5", "8", "11"]
        rows = (await press(pilot, "3")).splitlines()
        (eighth,) = [line.split() for line in rows if "page 2" in line]
        assert [*eighth[:3], *eighth[-3:]] == ["8", "108", "1.0", "page", "2", "Yes"]

    look(HELD, act, size=(110, 32))


def test_the_place_of_a_missing_page_stays_empty_before_the_page_that_follows_it() -> None:
    missing = Finding(4, Fault.MISSING, "The printed numbers jump from 3 to 5.")

    async def act(pilot: Pilot[object]) -> None:
        assert "pictures [3, None, 4] look at [4]" in text(pilot.app)
        shown = await press(pilot, "2")
        assert f" 3 ───┰─────{LOW_WIDE_PEG} missing {LOW_WIDE_PEG}─ " in shown
        assert f"  ─{LOW_WIDE_PEG}─── 4 ───{LOW_WIDE_PEG}─" in shown

    look(book_of(readings_of(6), missing), act, size=(110, 32))


def test_where_a_page_is_missing_is_not_always_known() -> None:
    somewhere = Finding(4, Fault.MISSING, "A page is missing between 2 and 4.", since=2)

    async def act(pilot: Pilot[object]) -> None:
        assert "None" not in text(pilot.app)

    look(book_of(readings_of(6), somewhere), act)


@pytest.mark.parametrize("size", [(60, 15), (80, 24), (110, 32)])
def test_a_book_without_faults_shows_its_first_pages(size: tuple[int, int]) -> None:
    async def act(pilot: Pilot[object]) -> None:
        shown = text(pilot.app)
        assert ("This book can go to a marker\n" in shown) == (size[1] < ROOM)
        assert "Nothing to look at on 12 pages\n" in shown
        assert not selected(shown)
        assert ("pictures [1, 2] look at []" in shown) == (size[1] >= 24)
        assert "█" not in shown.partition("Nothing to look")[2].partition("pictures")[2].partition("─")[0]
        assert LOW_WIDE_PEG not in await press(pilot, "2")

    look(book_of(readings_of(12)), act, size)


def test_what_a_clerk_should_know_stands_below_the_verdict() -> None:
    note = "Little or nothing is written on page 4."

    async def act(pilot: Pilot[object]) -> None:
        assert note in text(pilot.app)

    look(book_of(readings_of(4), notes=(note,)), act)


@pytest.mark.parametrize("count", [1, 40, 99])
@pytest.mark.parametrize("size", [(60, 15), (80, 24), (110, 32)])
def test_every_page_of_a_short_and_a_long_book_can_be_reached(count: int, size: tuple[int, int]) -> None:
    async def act(pilot: Pilot[object]) -> None:
        shown = await press(pilot, "2", "end")
        assert f"▌{count} " in shown
        assert f"Printed number  {count + 100}" in shown
        assert selected(await press(pilot, "3", "end"))[0].split()[:2] == [str(count), str(count + 100)]
        assert all(len(line) <= size[0] for line in text(pilot.app).splitlines())

    look(book_of(readings_of(count)), act, size)


def test_another_size_of_the_window_keeps_the_page() -> None:
    async def act(pilot: Pilot[object]) -> None:
        await press(pilot, "2", *["right"] * 9)
        for size in [(60, 15), (200, 60), (80, 24)]:
            await pilot.resize_terminal(*size)
            await pilot.pause()
            assert "▌10 " in text(pilot.app)
            assert "Printed number  110" in text(pilot.app)

    look(HELD, act)


def test_the_help_opens_over_every_tab_and_goes_away() -> None:
    async def act(pilot: Pilot[object]) -> None:
        await press(pilot, "3")
        for away in ["escape", "question_mark"]:
            assert "the number printed on the page" in await press(pilot, "question_mark")
            assert "Handwriting: 1 is usual" in await press(pilot, away)

    assert look(HELD, act, size=(60, 15)) is None


def test_the_result_opens_in_the_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []

    async def act(pilot: Pilot[object]) -> None:
        monkeypatch.setattr(pilot.app, "open_url", opened.append)
        await press(pilot, "o")

    look(HELD, act)
    assert opened == [HELD.page.absolute().as_uri()]


@pytest.mark.parametrize("keys", [["q"], ["ctrl+c"], ["question_mark", "q"]])
def test_quitting_gives_the_result_back_to_the_command_line(keys: list[str]) -> None:
    async def act(pilot: Pilot[object]) -> None:
        await pilot.press(*keys)

    assert look(HELD, act) is HELD
