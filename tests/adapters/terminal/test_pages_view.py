import asyncio
from collections.abc import Awaitable, Callable
from threading import Event

import pytest
from PIL import Image
from textual.app import App, ComposeResult
from textual.pilot import Pilot

from pagereader.adapters.terminal.album import KEPT, Album, DrawPage
from pagereader.adapters.terminal.look import theme
from pagereader.adapters.terminal.pages_view import PagesView, arranged
from pagereader.adapters.terminal.pictures import Pictures

COLOURS = {1: "#404040", 2: "#808080", 3: "#606060"}  # Plain greys stay as they are.


def plain_page(number: int) -> Image.Image:
    return Image.new("RGB", (70, 100), COLOURS.get(number, "#404040"))


class Host(App[None]):
    def __init__(self, draw: DrawPage) -> None:
        super().__init__()
        self.register_theme(theme(None))
        self.theme = "paper"
        self.view = PagesView(Album(40, draw, Pictures(None, lambda _: None, lambda: (10, 20))))

    def compose(self) -> ComposeResult:
        yield self.view


type Look = Callable[[PagesView, Pilot[None]], Awaitable[None]]


def on_screen(draw: DrawPage, look: Look, size: tuple[int, int] = (80, 24)) -> None:
    async def run() -> None:
        app = Host(draw)
        async with app.run_test(size=size) as pilot:
            await look(app.view, pilot)

    asyncio.run(run())


def text(view: PagesView) -> str:
    return "\n".join(view.render_line(y).text.rstrip() for y in range(view.size.height))


def colours(view: PagesView, of: str) -> set[str]:
    """The colours of the letters in the parts that hold `of`."""
    return {
        segment.style.color.triplet.hex
        for y in range(view.size.height)
        for segment in view.render_line(y)
        if of in segment.text and segment.style and segment.style.color and segment.style.color.triplet
    }


async def settled(view: PagesView, pilot: Pilot[None]) -> None:
    await pilot.pause()
    await view.app.workers.wait_for_complete()
    await pilot.pause()


def test_the_pages_hang_beside_each_other_and_the_one_to_look_at_says_so() -> None:
    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1, 2], {2})
        await settled(view, pilot)
        shown = text(view)
        assert "page 1" in shown and "page 2   look here" in shown and "page 1   look" not in shown
        assert shown.splitlines()[0].count("╂") == shown.splitlines()[0].count("█") == 2
        paper = view.app.current_theme
        assert colours(view, "page 1") == {paper.secondary}
        assert colours(view, "page 2") == colours(view, "█") == {paper.error}
        assert {COLOURS[1], COLOURS[2]} == colours(view, "▀")

    on_screen(plain_page, look)


def test_the_page_keeps_its_shape() -> None:
    def lying(_: int) -> Image.Image:
        return Image.new("RGB", (200, 100), "#404040")

    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1], {1})
        await settled(view, pilot)
        rows = [line for line in text(view).splitlines() if "▀" in line]
        assert abs(rows[0].count("▀") - 4 * len(rows)) <= 3

    on_screen(lying, look)


@pytest.mark.parametrize(
    ("shapes", "width", "height", "beside"), [([0.7, 0.7], 64, 20, True), ([1.4, 1.4], 40, 40, False)]
)
def test_the_pages_hang_the_way_that_makes_them_larger(
    shapes: list[float], width: int, height: int, beside: bool
) -> None:
    how, rows = arranged(shapes, width, height, 2)
    assert how == beside
    assert rows <= height
    assert (sum if beside else max)(round(rows * shape * 2) for shape in shapes) <= width + 2


def test_a_missing_page_has_an_empty_place_with_red_pegs() -> None:
    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1, None, 2], {2})
        await settled(view, pilot)
        rope, *_, labels = [line for line in text(view).splitlines() if line]
        assert labels.split() == ["page", "1", "missing", "page", "2", "look", "here"]
        assert rope.count("█") == 4
        middle = labels.index("missing") + 3
        assert all(line[middle : middle + 1] in ("", " ") for line in text(view).splitlines()[1:18])

    on_screen(plain_page, look, (100, 24))


def test_a_late_page_does_not_come_back() -> None:
    go, asked = Event(), []

    def slow(number: int) -> Image.Image:
        asked.append(number)
        go.wait(5)
        return plain_page(number)

    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1, 2], set())
        while not asked:
            await pilot.pause(0.01)
        view.show([3], {3})
        go.set()
        await settled(view, pilot)
        assert "page 3" in text(view) and "page 1" not in text(view)
        assert asked == [1, 3]

    on_screen(slow, look)


def test_a_page_that_cannot_be_drawn() -> None:
    def broken(number: int) -> Image.Image:
        if number == 14:
            raise ValueError("damaged")
        return plain_page(number)

    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([14, 1], {14})
        await settled(view, pilot)
        assert "Page 14 could not be" in " ".join(text(view).split())
        assert "▀" in text(view)

    on_screen(broken, look)


def test_a_narrow_screen_keeps_the_page_to_look_at() -> None:
    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1, 2, 3], {3})
        await settled(view, pilot)
        assert "3" in text(view) and "page 1" not in text(view)

    on_screen(plain_page, look, size=(16, 12))


def test_a_low_screen_shows_nothing_until_there_is_room() -> None:
    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1, 2], {2})
        await settled(view, pilot)
        assert not text(view).strip()
        await pilot.resize_terminal(80, 24)
        await settled(view, pilot)
        assert "▀" in text(view)

    on_screen(plain_page, look, size=(80, 5))


def test_drawn_pages_are_kept_but_not_all_of_them() -> None:
    asked: list[int] = []

    def draw(number: int) -> Image.Image:
        asked.append(number)
        return plain_page(number)

    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        for number in [1, 2, 1, *range(3, KEPT + 2), 1, 2]:
            view.show([number], set())
            await settled(view, pilot)
        assert asked == [1, 2, *range(3, KEPT + 2), 2]

    on_screen(draw, look)


def test_faint_writing_is_made_darker() -> None:
    def faint(_: int) -> Image.Image:
        page = Image.new("RGB", (70, 100), "#f0f0f0")
        page.paste("#c0c0c0", (0, 40, 70, 50))
        return page

    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1], {1})
        await settled(view, pilot)
        assert min(colours(view, "▀")) <= "#a0a0a0"

    on_screen(faint, look)
