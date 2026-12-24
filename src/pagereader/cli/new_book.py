"""The command for one new book: from the PDF of the scanner to "can it go to a marker"."""

import argparse
from collections.abc import Sequence
from functools import partial

from ..adapters.book_file import take_in
from ..adapters.book_page import book_page
from ..adapters.pictures import Blank, draw
from ..application.new_book import check_new, draw_book, notes, outcome, scanned, to_ask
from ..domain.errors import CannotContinue
from ..domain.pages import Picture, Region
from .answering import complete, say
from .local import LOCAL, PICTURES, write_screen


def check_book(options: argparse.Namespace) -> None:
    folder, pages = take_in(options.pdf, LOCAL / "books")
    scan = scanned(options.pdf.stem, pages)

    def drawn(regions: Sequence[Region]) -> Picture | None:
        try:
            return draw(regions, folder)
        except Blank:
            return None

    try:
        say(f"Drawing the {pages} pages of {options.pdf.name}.")
        pins = draw_book(scan, drawn, PICTURES.keep)
        reader = complete(options.reader, partial(to_ask, scan, pins), folder, live=True)
    except KeyboardInterrupt:
        raise CannotContinue("Stopped. Run the same command again to go on from here.") from None
    checked = check_new(scan, pins, reader)
    screen = book_page(scan.id, checked, folder, masks=None, notes=notes(checked, pins))
    print(outcome(checked, pins))
    write_screen(folder.name, screen)
