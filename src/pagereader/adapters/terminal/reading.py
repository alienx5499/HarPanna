"""While the book is read: every page is hung up as soon as it is read, and below them how far it is."""

from textual.app import ComposeResult
from textual.containers import Vertical, VerticalScroll
from textual.content import Content
from textual.widget import Widget

from .album import Album
from .sheets import Sheets
from .watching import Progress


class Reading(Vertical):
    DEFAULT_CSS = "Reading VerticalScroll { height: 1fr; scrollbar-size-vertical: 0; }"

    def __init__(self, progress: Progress, album: Album) -> None:
        super().__init__()
        self._sheets = Sheets(album, progress.pages)
        self._line = ProgressLine(progress)

    def compose(self) -> ComposeResult:
        with VerticalScroll(can_focus=False):
            yield self._sheets
        yield self._line

    def show(self, progress: Progress) -> None:
        self._sheets.show(progress.pages)
        self._line.show(progress)

    def stopping(self) -> None:
        self._line.say("Stopping after this answer")


class ProgressLine(Widget):
    DEFAULT_CSS = "ProgressLine { height: 2; margin-top: 1; }"

    def __init__(self, progress: Progress) -> None:
        super().__init__()
        self._progress, self._doing = progress, progress.doing

    def show(self, progress: Progress) -> None:
        self._progress = progress
        self.say(progress.doing)

    def say(self, doing: str) -> None:
        self._doing = doing
        self.refresh()

    def render(self) -> Content:
        done, of, width = self._progress.done, self._progress.of, self.content_size.width
        told = [f"{done} of {of} answers", *self._progress.pace] if of else []
        while told and len("   ".join(told)) + len(self._doing) + 2 > width:
            told.pop()
        full = width * done // max(of, 1)
        return Content.assemble(
            ("━" * full, "$primary"),
            ("─" * (width - full), "$thin"),
            "\n",
            self._doing,
            ("   ".join(told).rjust(width - len(self._doing)), "$secondary"),
        )
