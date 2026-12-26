"""Rows of which one is chosen. It is bold and has a mark in the margin."""

from collections.abc import Sequence
from typing import ClassVar

from textual.binding import Binding, BindingType
from textual.content import Content
from textual.widgets import OptionList

MARGIN = 2
"""Columns for the mark. The text of a row starts below the text above the list."""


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
        color: ansi_default; background: ansi_default; text-style: bold;
    }
    Choice > .option-list--option-hover { background: ansi_default; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("j", "cursor_down", show=False),
        Binding("k", "cursor_up", show=False),
    ]

    def __init__(self, rows: Sequence[Content], *, id: str | None = None) -> None:
        self._rows = rows
        super().__init__(*(self._row(index) for index in range(len(rows))), id=id)
        if rows:
            self.highlighted = 0

    def _row(self, index: int, chosen: bool = False) -> Content:
        return Content.assemble(("▸ " if chosen else " " * MARGIN, "$primary"), self._rows[index])

    def watch_highlighted(self, highlighted: int | None) -> None:
        super().watch_highlighted(highlighted)
        for index in range(len(self._rows)):
            self.replace_option_prompt_at_index(index, self._row(index, chosen=index == highlighted))
