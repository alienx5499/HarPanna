"""The command for one new book: from the PDF of the scanner to "can it go to a marker"."""

import argparse
import os
import sys
from functools import partial
from pathlib import Path
from tempfile import TemporaryFile
from typing import IO

from ..adapters.book_file import alone, take_in
from ..adapters.book_page import book_page
from ..adapters.masking import masked_page
from ..adapters.terminal.watching import CheckedBook, Watcher
from ..application.checking import check_scan
from ..application.new_book import draw_book, notes, outcome, scanned, to_ask
from ..domain.books import Scan
from ..domain.errors import CannotContinue
from ..domain.pages import Picture
from .answering import complete, say
from .local import LOCAL, PICTURES, draw_unless_empty, write_screen

# Lazy, so that nobody waits for the screens when the output goes to a file or another program.
lazy from ..adapters.terminal.app import BookApp
lazy from ..adapters.terminal.asking import ask


def check_book(options: argparse.Namespace) -> None:
    folder, pages = take_in(options.pdf, LOCAL / "books")
    scan = scanned(options.pdf.stem, pages)
    check = partial(_check, options.reader, scan, folder)
    try:
        if _has_screens():
            book = _on_screens(options.pdf.name, scan, folder, check)
        else:
            say(f"Drawing the {pages} page{'s' * (pages > 1)} of {options.pdf.name}.")
            book = check()
    except KeyboardInterrupt:
        raise CannotContinue("Stopped. Run the same command again to go on from here.") from None
    print(" ".join(book.said))
    print(book.page)


def _check(
    reader: str, scan: Scan, folder: Path, watcher: Watcher | None = None, messages: IO[str] | None = None
) -> CheckedBook:
    def keep(picture: Picture) -> None:
        if watcher:
            watcher.go_on()
        PICTURES.keep(picture)

    with alone(folder):
        pins = draw_book(scan, partial(draw_unless_empty, documents=folder), keep)
        follow = partial(watcher.follow, pins) if watcher else None
        answers = complete(reader, to_ask(scan, pins), folder, live=True, follow=follow, messages=messages)
    checked = check_scan(scan, pins, answers)
    noted = notes(checked, pins)
    screen = book_page(scan.id, checked, folder, masks=None, published=False, notes=noted)
    said = tuple(outcome(checked, pins))
    return CheckedBook(checked, said, tuple(noted), write_screen(folder.name, screen))


def _has_screens() -> bool:
    """The screens read keys from the input and are drawn on the error output, so both must be terminals."""
    streams = (sys.stdin, sys.stdout, sys.stderr)
    return all(each.isatty() for each in streams) and os.environ.get("TERM") != "dumb"


def _on_screens(name: str, scan: Scan, folder: Path, check: partial[CheckedBook]) -> CheckedBook:
    with TemporaryFile("w+", encoding="utf-8", errors="replace") as messages:
        ended = BookApp(
            name,
            scan,
            partial(check, messages=messages),
            lambda page: masked_page(scan.sheets[page - 1], folder, masks=None),
            answer=ask(sys.stdin.fileno()),
        ).run()
        if isinstance(ended, CheckedBook):
            return ended
        if not isinstance(ended, KeyboardInterrupt):
            messages.seek(0)
            print(messages.read(), end="", file=sys.stderr)
        raise ended or CannotContinue("The screens stopped, see above. Run the same command again to go on.")
