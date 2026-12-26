"""What the check says about the whole book, in large letters where there is room."""

from rich.text import Text
from textual.geometry import Size
from textual.widget import Widget

from .letters import large
from .look import INK_ON_PAPER, PAPER, SHADOW, SOFT_SHADOW

ROOM = 28
"""Rows of the window from which large letters leave enough for the pages."""


class Verdict(Widget):
    DEFAULT_CSS = "Verdict { height: auto; }"

    def __init__(self, said: str, *, held: bool) -> None:
        super().__init__()
        self._said, self._held = said, held

    def get_content_height(self, container: Size, viewport: Size, width: int) -> int:
        return len(self._lines(width))

    def render(self) -> Text:
        return Text("\n").join(self._lines(self.size.width))

    def _lines(self, width: int) -> list[Text]:
        theme, plain = self.app.current_theme, Text(self._said, style="bold")
        if self.app.no_color or self.app.size.height < ROOM:
            return [plain]
        front, behind = (PAPER, SHADOW) if theme.dark else (INK_ON_PAPER, SOFT_SHADOW)
        made = large(self._said, width, (front, behind, theme.error or ""), pegs=self._held)
        return [row for art in made for row in art.rows()] if made else [plain]
