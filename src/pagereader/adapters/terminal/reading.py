"""While the book is read: every page as a sheet, and below them how far it is."""

from textual.app import ComposeResult
from textual.containers import Vertical, VerticalScroll
from textual.content import Content
from textual.geometry import Size
from textual.widget import Widget

from .sheets import Sheets, progress_marks
from .watching import Progress

DOING, ONE_LINE = 28, 92
"""Columns for what is being done, and the width from which all of the progress stands in one line."""


class Reading(Vertical):
    DEFAULT_CSS = """
    Reading VerticalScroll { height: 1fr; scrollbar-size-vertical: 0; }
    """

    def __init__(self, progress: Progress) -> None:
        super().__init__()
        self._sheets = Sheets(progress.pages, progress_marks(progress.pages))
        self._line = ProgressLine(progress)

    def compose(self) -> ComposeResult:
        with VerticalScroll(can_focus=False):
            yield self._sheets
        yield self._line

    def show(self, progress: Progress) -> None:
        self._sheets.show(progress.pages, progress_marks(progress.pages))
        self._line.show(progress)

    def stopping(self) -> None:
        self._line.say("Stopping after this answer")


class ProgressLine(Widget):
    DEFAULT_CSS = "ProgressLine { height: auto; padding: 0 2; margin-top: 1; }"

    def __init__(self, progress: Progress) -> None:
        super().__init__()
        self._progress, self._doing = progress, progress.doing

    def show(self, progress: Progress) -> None:
        self._progress = progress
        self.say(progress.doing)

    def say(self, doing: str) -> None:
        self._doing = doing
        self.refresh()

    def get_content_height(self, container: Size, viewport: Size, width: int) -> int:
        return 1 if width >= ONE_LINE else 2

    def render(self) -> Content:
        done, of, width = self._progress.done, self._progress.of, self.content_size.width
        told = [f"{done} of {of} answers", *self._progress.pace] if of else []
        facts = "   ".join(told)
        if len(facts) > width:
            facts = "   ".join(told[:-1])
        beside = width >= ONE_LINE
        room = width - DOING - (len(facts) + 2 if beside and facts else 0)
        full = room * done // max(of, 1)
        return Content.assemble(
            f"{self._doing:<{DOING}}",
            ("━" * full, "$primary"),
            ("─" * (room - full), "$secondary"),
            ("  " if beside else "\n") + facts,
        )
