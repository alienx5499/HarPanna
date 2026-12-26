"""The first tab: the verdict, what to look at, and the pages of the chosen finding."""

from textual.app import ComposeResult
from textual.containers import Container, Vertical
from textual.content import Content
from textual.message import Message
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import OptionList, Static

from ...domain.books import Fault, Finding
from ..book_page import Spread, beside, to_look_at
from .album import Album
from .choice import Choice
from .line import whole_book
from .pages_view import PagesView, Place
from .verdict import Verdict
from .watching import CheckedBook


class OpenPage(Message):
    """Somebody wants to see this page as large as the window."""

    def __init__(self, page: int) -> None:
        super().__init__()
        self.page = page


class Result(Vertical):
    DEFAULT_CSS = """
    Result Choice { height: auto; max-height: 60%; }
    Result #reason, Result #notes { margin: 1 0 0 2; }
    Result #notes { color: $secondary; }
    """

    def __init__(self, book: CheckedBook, album: Album) -> None:
        super().__init__()
        self._book, self._flagged = book, book.checked.flagged
        self._views = to_look_at(book.checked)
        self._reason = Static(id="reason", markup=False)
        self._pages = PagesView(album)
        self._line = BookLine(len(book.checked.readings), self._flagged)

    def compose(self) -> ComposeResult:
        count = len(self._book.checked.readings)
        pages = f"{count} page{'s' * (count > 1)}"
        yield Verdict(self._book.said[0].rstrip("."), held=bool(self._flagged))
        told = (
            f"{len(self._flagged)} of {pages} to look at"
            if self._flagged
            else f"Nothing to look at on {pages}"
        )
        yield Static(told, id="count")
        with Container(classes="split"):
            with Vertical(classes="left"):
                if self._views:
                    yield Choice(_rows(self._views, self._book.checked.findings))
                    yield self._reason
                if self._book.notes:
                    yield Static("\n".join(self._book.notes), id="notes", markup=False)
            yield self._pages
        yield self._line

    def on_mount(self) -> None:
        if not self._views:
            self._show(beside(1, len(self._book.checked.readings)))

    def on_option_list_option_highlighted(self, message: OptionList.OptionHighlighted) -> None:
        view = self._views[message.option_index]
        findings = self._book.checked.findings
        self._reason.update(view.reason)
        self._show(view.shows, findings[message.option_index] if findings else None)

    def on_option_list_option_selected(self, message: OptionList.OptionSelected) -> None:
        self.post_message(OpenPage(self._views[message.option_index].place))

    def _show(self, pages: tuple[int, ...], finding: Finding | None = None) -> None:
        gap = finding and before_gap(finding)
        places: list[Place] = [place for page in pages for place in ([None, page] if page == gap else [page])]
        self._pages.show(places, self._flagged)
        self._line.show(pages)


def before_gap(finding: Finding) -> int | None:
    """The page that has the place of a missing one before it, when it is known where that is."""
    return finding.place if finding.fault is Fault.MISSING and finding.since is None else None


def _rows(views: list[Spread], findings: tuple[Finding, ...]) -> list[Content]:
    """The pages, and then in words what is there, each in a column of its own."""
    cells = [(view.where.partition(" ")[2] or str(view.place), view.title) for view in views]
    if findings:
        told = [finding.fault.shown for finding in findings]
        cells = [
            (page, f"{words[0].upper()}{words[1:]}") for (page, _), words in zip(cells, told, strict=True)
        ]
    wide = max(len(page) for page, _ in cells)
    return [Content.assemble((page.rjust(wide), ""), "   ", words) for page, words in cells]


class BookLine(Widget):
    """The whole book as one thin line, which shows where in it the pages above are."""

    DEFAULT_CSS = "BookLine { height: 2; margin-top: 1; }"

    def __init__(self, count: int, look: set[int]) -> None:
        super().__init__()
        self._count, self._look = count, look
        self._shown: tuple[int, ...] = ()

    def show(self, pages: tuple[int, ...]) -> None:
        self._shown = pages
        self.refresh()

    def render_line(self, y: int) -> Strip:
        width = self.size.width
        strips = whole_book(self._count, self._shown, self._look, width, self.app.current_theme)
        return (strips[y] if strips else Strip([])).crop_extend(0, width, self.rich_style)
