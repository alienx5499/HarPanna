import asyncio
import threading
from collections.abc import Awaitable, Callable

from PIL import Image
from textual.app import App, ComposeResult
from textual.pilot import Pilot

from pagereader.adapters.terminal.pages_view import CORAL, CORAL_ON_LIGHT, DIM, KEPT, DrawPage, PagesView

COLOURS = {1: "#404040", 2: "#808080", 3: "#606060"}  # Plain greys stay as they are.


def plain_page(number: int) -> Image.Image:
    return Image.new("RGB", (70, 100), COLOURS.get(number, "#404040"))


class Host(App[None]):
    def __init__(self, draw: DrawPage) -> None:
        super().__init__()
        self.view = PagesView(draw)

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
    return "\n".join(view.render_line(y).text for y in range(view.size.height))


def colours(view: PagesView, of: str = "") -> set[str]:
    """The foreground colours of the segments that hold `of`."""
    return {
        segment.style.color.triplet.hex
        for y in range(view.size.height)
        for segment in view.render_line(y)
        if of in segment.text and segment.style and segment.style.color and segment.style.color.triplet
    }


async def settled(view: PagesView, pilot: Pilot[None]) -> None:
    for _ in range(500):
        await pilot.pause(0.01)
        if not view._drawing and "drawing" not in text(view):
            return
    raise AssertionError(text(view))


def test_labels_frames_and_pixels() -> None:
    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1, 2], {2})
        await settled(view, pilot)
        assert "page 1" in text(view) and "page 2" in text(view)
        normal = view.rich_style.color
        assert normal and normal.triplet
        assert colours(view, "page 1") == {normal.triplet.hex}
        assert colours(view, "page 2") == {CORAL}
        assert "page 2  look here" in text(view) and "page 1  look" not in text(view)
        assert colours(view, "┌") == {DIM, CORAL}
        assert {COLOURS[1], COLOURS[2]} <= colours(view, "▀")

    on_screen(plain_page, look)


def test_the_page_keeps_its_shape() -> None:
    def lying(number: int) -> Image.Image:
        return Image.new("RGB", (200, 100), "#404040")

    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1], {1})
        await settled(view, pilot)
        rows = [line for line in text(view).splitlines() if "▀" in line]
        assert abs(rows[0].count("▀") - 4 * len(rows)) <= 3

    on_screen(lying, look)


def test_says_drawing_while_the_page_is_on_its_way() -> None:
    go = threading.Event()

    def slow(number: int) -> Image.Image:
        go.wait(5)
        return plain_page(number)

    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1], {1})
        await pilot.pause()
        assert "drawing" in text(view) and "▀" not in text(view)
        go.set()
        await settled(view, pilot)
        assert "▀" in text(view)

    on_screen(slow, look)


def test_a_late_page_does_not_come_back() -> None:
    go, asked = threading.Event(), []

    def slow(number: int) -> Image.Image:
        asked.append(number)
        go.wait(5)
        return plain_page(number)

    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1, 2], set())
        await pilot.pause()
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
        said = " ".join(text(view).replace("│", " ").split())
        assert "could not be" in said and "drawn" in said
        assert "▀" in text(view)

    on_screen(broken, look)


def test_a_narrow_screen_keeps_the_flagged_page() -> None:
    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1, 2, 3], {3})
        await settled(view, pilot)
        assert "page 3 ▲" in text(view) and "page 1" not in text(view)

    on_screen(plain_page, look, size=(16, 24))


def test_a_low_screen_shows_only_the_labels() -> None:
    asked: list[int] = []

    def draw(number: int) -> Image.Image:
        asked.append(number)
        return plain_page(number)

    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1, 2], {2})
        await pilot.pause()
        assert text(view).strip() == "page 1  page 2  look here"
        assert not asked
        await pilot.resize_terminal(80, 24)
        await settled(view, pilot)
        assert "▀" in text(view) and asked == [1, 2]

    on_screen(draw, look, size=(80, 5))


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
    def faint(number: int) -> Image.Image:
        page = Image.new("RGB", (70, 100), "#f0f0f0")
        page.paste("#c0c0c0", (0, 40, 70, 50))
        return page

    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1], {1})
        await settled(view, pilot)
        assert min(colours(view, "▀") - {CORAL}) <= "#a0a0a0"

    on_screen(faint, look)


def test_a_light_theme_gets_a_darker_coral() -> None:
    async def look(view: PagesView, pilot: Pilot[None]) -> None:
        view.show([1], {1})
        await settled(view, pilot)
        view.app.theme = "textual-light"
        await pilot.pause()
        assert colours(view, "┌") == {CORAL_ON_LIGHT}

    on_screen(plain_page, look)
