"""The command for one new book: from the PDF of the scanner to "can it go to a marker"."""

import argparse
import sys
from contextlib import nullcontext
from functools import partial

from rich.console import Console

from ..adapters.book_file import take_in
from ..adapters.book_page import book_page
from ..adapters.book_panel import BookPanel
from ..application.checking import check_scan
from ..application.new_book import draw_book, notes, outcome, scanned, to_ask
from ..domain.errors import CannotContinue
from .answering import complete, say
from .local import LOCAL, PICTURES, draw_unless_empty, write_screen


def check_book(options: argparse.Namespace) -> None:
    folder, pages = take_in(options.pdf, LOCAL / "books")
    scan = scanned(options.pdf.stem, pages)

    try:
        say(f"Drawing the {pages} pages of {options.pdf.name}.")
        pins = draw_book(scan, partial(draw_unless_empty, documents=folder), PICTURES.keep)
        rounds = to_ask(scan, pins)
        with BookPanel(scan, pins, Console()) if sys.stdout.isatty() else nullcontext() as panel:
            follow = panel.follow if panel else None
            reader = complete(options.reader, rounds, folder, live=True, follow=follow)
            checked = check_scan(scan, pins, reader)
            said = outcome(checked, pins)
            if panel:
                panel.finish(checked, reader, said)
            else:
                print(" ".join(said))
    except KeyboardInterrupt:
        raise CannotContinue("Stopped. Run the same command again to go on from here.") from None
    screen = book_page(scan.id, checked, folder, masks=None, published=False, notes=notes(checked, pins))
    write_screen(folder.name, screen)
