"""The name of the program, drawn in when it starts. Any key or click skips it."""

from collections.abc import Mapping
from time import monotonic

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import Static

from pagereader.adapters.terminal import art

DRAW, HOLD = 0.9, 0.4
"""Seconds to draw in from the left, then to stand still."""
PEGS_AT = 0.75
"""The share of the drawing after which the pegs that hold the sheet appear."""
PEG = "#ff7a6b"
NAME = "har panna"


def _pictures(width: int, height: int) -> tuple[art.Art | None, art.Art | None] | None:
    """The logo and the lettering that fit above the caption, else the logo alone, else nothing."""
    logo, lettering = art.load("logo.txt"), art.load("lettering.txt")

    def fits(*pictures: art.Art | None) -> bool:
        return (
            all(pictures)
            and all(each.width <= width for each in pictures if each)
            and sum(each.height + 1 for each in pictures if each) + 1 <= height
        )

    if fits(logo, lettering):
        return logo, lettering
    if fits(lettering):
        return None, lettering
    if logo and logo.width <= width and logo.height + 4 <= height:  # with the name as a line of text
        return logo, None
    return None


def wanted(width: int, height: int, environment: Mapping[str, str]) -> bool:
    """Not in CI, not when it is switched off, and not in a terminal too small for the lettering."""
    if environment.get("CI") or environment.get("PAGEREADER_NO_SPLASH") == "1":
        return False
    return _pictures(width, height) is not None


class Splash(Screen[None]):
    """Plays the lettering, shows the caption below it, and leaves by itself."""

    DEFAULT_CSS = """
    Splash { align-vertical: middle; background: ansi_default; }
    Splash Static { width: auto; color: ansi_default; }
    Splash #caption { text-style: dim; }
    """

    def __init__(self, caption: str) -> None:
        super().__init__()
        self._caption = "".join(c for c in caption if c.isprintable())
        self._logo: art.Art | None = None
        self._lettering: art.Art | None = None

    def compose(self) -> ComposeResult:
        self._logo, self._lettering = _pictures(*self.app.size) or (None, None)
        yield Static(id="logo")
        yield Static(id="name")
        yield Static(Text(self._caption, no_wrap=True, overflow="ellipsis"), id="caption")

    def on_mount(self) -> None:
        self._started = monotonic()
        self.query_one("#logo").display = self._logo is not None
        name_width = self._lettering.width if self._lettering else len(NAME)
        self._place("#logo", self._logo.width if self._logo else 0, rows_above=0)
        self._place("#name", name_width, rows_above=1 if self._logo else 0)
        self._place("#caption", Text(self._caption).cell_len, rows_above=1)
        self._draw(0.0)
        self.set_interval(1 / 30, self._tick)

    def _place(self, where: str, width: int, *, rows_above: int) -> None:
        # Centred, then moved left onto the grid of two columns.
        left = max(0, (self.app.size.width - width) // 4 * 2)
        self.query_one(where).styles.margin = (rows_above, 0, 0, left)

    def _tick(self) -> None:
        elapsed = monotonic() - self._started
        self._draw(min(1.0, elapsed / DRAW))
        if elapsed >= DRAW + HOLD:
            self._leave()

    def _draw(self, share: float) -> None:
        # The sheet and the name are complete when the pegs appear.
        across = min(1.0, share / PEGS_AT)
        for where, picture in (("#logo", self._logo), ("#name", self._lettering)):
            if picture:
                shown_now = picture if share >= PEGS_AT else picture.without(PEG)
                self._put(where, shown_now.rows(round(across * picture.width)))
        if not self._lettering:
            shown = NAME[: round(across * len(NAME))].ljust(len(NAME))
            self._put("#name", [Text(shown, style="bold")])

    def _put(self, where: str, rows: list[Text]) -> None:
        self.query_one(where, Static).update(Text("\n").join(rows))

    def _leave(self) -> None:
        # Only while on top: the app may have covered it, or a key may have sent it away already.
        if self.is_attached and self.app.screen is self:
            self.dismiss()

    def on_key(self, event: events.Key) -> None:
        event.stop()
        event.prevent_default()
        self._leave()

    def on_click(self) -> None:
        self._leave()
