"""Rows of which one is chosen. It lies on a lighter surface and has a bar at its left."""

from collections.abc import Sequence
from typing import Any, ClassVar

from rich.segment import Segment, Segments
from rich.style import Style
from textual.binding import Binding, BindingType
from textual.content import Content
from textual.scrollbar import ScrollBarRender
from textual.widgets import OptionList

MARGIN = 2
"""Columns for the bar."""


class ThinBar(ScrollBarRender):
    """One quiet line, as long as the part that is shown."""

    @classmethod
    def render_bar(cls, *args: Any, **more: Any) -> Segments:
        made = super().render_bar(*args, **more)
        line = Style(color=more["bar_color"])
        return Segments([_thin(part, line) for part in made.segments], new_lines=True)


def _thin(part: Segment, line: Style) -> Segment:
    if part.style is None or part.style.color is None:
        return Segment(" ", Style(meta=part.style.meta if part.style else None))
    return Segment("▕", line + Style(meta=part.style.meta))


class Choice(OptionList):
    DEFAULT_CSS = """
    Choice, Choice:focus {
        border: none; padding: 0; background: ansi_default; background-tint: transparent;
        text-wrap: nowrap; text-overflow: ellipsis;
        scrollbar-size-vertical: 1; scrollbar-color: $secondary; scrollbar-color-hover: $secondary;
        scrollbar-color-active: $primary; scrollbar-background: ansi_default;
        scrollbar-background-hover: ansi_default; scrollbar-background-active: ansi_default;
    }
    Choice > .option-list--option { padding: 0; }
    Choice > .option-list--option-highlighted, Choice:focus > .option-list--option-highlighted {
        color: ansi_default; background: $chosen; text-style: bold;
    }
    Choice > .option-list--option-hover { background: ansi_default; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("j", "cursor_down", show=False),
        Binding("k", "cursor_up", show=False),
    ]

    def __init__(self, rows: Sequence[Content], *, id: str | None = None) -> None:
        self._rows = rows
        self._marked: int | None = None
        super().__init__(*(self._row(index) for index in range(len(rows))), id=id)
        self.vertical_scrollbar.renderer = ThinBar  # type: ignore[misc]
        if rows:
            self.highlighted = 0

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        # In a window that is too small the list has no lines, and a step of one page would look for them.
        return bool(self.size) or action not in ("page_up", "page_down")

    def _row(self, index: int, chosen: bool = False) -> Content:
        return Content.assemble(("▌ " if chosen else " " * MARGIN, "$primary"), self._rows[index])

    def watch_highlighted(self, highlighted: int | None) -> None:
        super().watch_highlighted(highlighted)
        for index in {self._marked, highlighted}:
            if index is not None:
                self.replace_option_prompt_at_index(index, self._row(index, chosen=index == highlighted))
        self._marked = highlighted
