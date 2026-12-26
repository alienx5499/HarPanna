"""The bar on top with the name of the book and the tabs, and the bar below with the keys."""

from collections.abc import Sequence

from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.content import Content
from textual.message import Message
from textual.reactive import reactive
from textual.widgets import Static

TABS = ("Result", "Pages", "What was read")


class TopBar(Horizontal):
    DEFAULT_CSS = """
    TopBar { height: 1; background: $bar; padding: 0 1 0 2; }
    
    """

    def __init__(self, name: str, pages: int, tabs: TabLine | None = None) -> None:
        super().__init__()
        self._title = Title(name, f"{pages} page{'s' * (pages > 1)}")
        self._tabs = tabs

    def compose(self) -> ComposeResult:
        yield self._title
        if self._tabs:
            yield self._tabs


class Title(Static):
    """The name of the program and of the book, and how many pages it has, where there is room for that."""

    DEFAULT_CSS = "Title { width: 1fr; text-wrap: nowrap; text-overflow: ellipsis; }"

    def __init__(self, name: str, pages: str) -> None:
        super().__init__()
        self._book, self._count = Content.assemble(("har panna", "bold"), f"  {name}"), pages

    def render(self) -> Content:
        whole = Content.assemble(self._book, "  ", (self._count, "$secondary"))
        return whole if whole.cell_length <= self.size.width else self._book


class TabLine(Static):
    """The names of the tabs. The open one stands on a lighter surface."""

    DEFAULT_CSS = "TabLine { width: auto; }"
    current: reactive[int] = reactive(0)

    class Picked(Message):
        def __init__(self, index: int) -> None:
            super().__init__()
            self.index = index

    def render(self) -> Content:
        opened = "reverse" if self.app.no_color else "bold $primary on $chosen"
        return Content(" ").join(
            Content.styled(f" {number} {name} ", opened if number == self.current + 1 else "")
            for number, name in enumerate(TABS, start=1)
        )

    def on_click(self, event: events.Click) -> None:
        at, end = event.get_content_offset(self), 0
        for index, name in enumerate(TABS):
            start, end = end, end + len(f" 1 {name} ")
            if at and start <= at.x < end:
                self.post_message(self.Picked(index))
            end += 1


class Keys(Static):
    """The first and the last key are always there, the others as far as there is room."""

    DEFAULT_CSS = "Keys { height: 1; background: $bar; padding: 0 2; }"

    def __init__(self, *keys: tuple[str, str]) -> None:
        super().__init__()
        self.show(keys)

    def show(self, keys: Sequence[tuple[str, str]]) -> None:
        self._keys = [Content.assemble(key, (f" {does}", "$secondary")) for key, does in keys]
        self.refresh()

    def render(self) -> Content:
        parts = list(self._keys)
        while (line := Content("   ").join(parts)).cell_length > self.content_size.width and len(parts) > 2:
            del parts[-2]
        return line
