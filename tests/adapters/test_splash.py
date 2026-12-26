import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest
from textual.app import App
from textual.pilot import Pilot
from textual.widgets import Static

from pagereader.adapters.terminal import art, splash
from pagereader.adapters.terminal.splash import Splash, wanted

LETTERING = "ff0000\n\nHARPANNA\n\n11111111\n"


class Host(App[None]):
    BINDINGS = [("q", "quit", "Quit")]  # noqa: RUF012

    def __init__(self, caption: str = "reading book.pdf") -> None:
        super().__init__()
        self.opening = Splash(caption)
        self.left = 0

    def on_mount(self) -> None:
        self.push_screen(self.opening, lambda _: self._left())

    def _left(self) -> None:
        self.left += 1

    def shown(self) -> str:
        return "\n".join(str(static.render()) for static in self.opening.query(Static))


def play(act: Callable[[Host, Pilot[None]], Awaitable[None]], app: Host | None = None) -> Host:
    host = app or Host()

    async def run() -> None:
        async with host.run_test(size=(80, 24)) as pilot:
            await act(host, pilot)

    asyncio.run(run())
    return host


async def settle(host: Host, pilot: Pilot[None]) -> None:
    await pilot.pause(splash.DRAW + splash.HOLD + 0.4)


@pytest.fixture
def lettering(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "lettering.txt").write_text(LETTERING, encoding="utf-8")
    (tmp_path / "logo.txt").write_bytes((art.FOLDER / "logo.txt").read_bytes())
    monkeypatch.setattr(art, "FOLDER", tmp_path)


def test_the_logo_and_the_name_show_and_it_leaves_by_itself() -> None:
    seen = []

    async def act(host: Host, pilot: Pilot[None]) -> None:
        await pilot.pause(splash.DRAW + 0.1)
        seen.append(host.shown())
        await settle(host, pilot)

    host = play(act)

    assert "har panna" in seen[0] and "reading book.pdf" in seen[0] and "█" in seen[0]
    assert host.left == 1


def test_the_lettering_takes_the_place_of_the_name_when_its_file_is_there(lettering: None) -> None:
    seen = []

    async def act(host: Host, pilot: Pilot[None]) -> None:
        await pilot.pause(splash.DRAW + 0.1)
        seen.append(host.shown())

    play(act)

    assert "HARPANNA" in seen[0] and "har panna" not in seen[0]


@pytest.mark.parametrize("key", ["x", "q", "tab", "escape", "enter"])
def test_any_key_skips_it_and_does_nothing_else(key: str) -> None:
    seen = []

    async def act(host: Host, pilot: Pilot[None]) -> None:
        await pilot.press(key)
        seen.append((host.left, host.is_running))
        await settle(host, pilot)

    host = play(act)

    assert seen == [(1, True)] and host.left == 1


def test_a_click_skips_it() -> None:
    seen = []

    async def act(host: Host, pilot: Pilot[None]) -> None:
        await pilot.click()
        await pilot.pause()
        seen.append(host.left)

    play(act)

    assert seen == [1]


def test_the_app_may_take_it_away_early() -> None:
    async def act(host: Host, pilot: Pilot[None]) -> None:
        host.pop_screen()
        await settle(host, pilot)

    assert play(act).return_code is None


def test_a_caption_cannot_send_control_characters() -> None:
    seen = []

    async def act(host: Host, pilot: Pilot[None]) -> None:
        await pilot.pause()
        seen.append(host.shown())

    play(act, Host("[red]a\x1b[2J.pdf\n"))

    assert "[red]a[2J.pdf" in seen[0] and "\x1b" not in seen[0]


def test_wanted_in_an_ordinary_terminal() -> None:
    assert wanted(80, 24, {})
    assert wanted(110, 34, {"CI": "", "PAGEREADER_NO_SPLASH": "0"})


@pytest.mark.parametrize(
    ("width", "height", "environment"),
    [(80, 24, {"CI": "true"}), (80, 24, {"PAGEREADER_NO_SPLASH": "1"}), (60, 20, {}), (20, 40, {})],
)
def test_not_wanted(width: int, height: int, environment: dict[str, str]) -> None:
    assert not wanted(width, height, environment)


def test_the_size_needed_is_that_of_the_lettering_once_it_is_there(lettering: None) -> None:
    assert wanted(20, 8, {})
    assert not wanted(7, 24, {})


@pytest.mark.parametrize(
    ("size", "seen"), [((110, 34), (True, True)), ((100, 20), (False, True)), ((80, 24), (True, False))]
)
def test_the_real_pictures_give_way_when_the_terminal_is_small(
    size: tuple[int, int], seen: tuple[bool, bool]
) -> None:
    pictures = splash._pictures(*size)
    assert pictures is not None
    assert tuple(picture is not None for picture in pictures) == seen
