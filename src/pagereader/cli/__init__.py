"""Command line. It only connects the parts."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from ..adapters.models import MODELS
from ..domain.errors import CannotContinue
from .answering import IDENTITIES
from .new_book import check_book
from .sets import check, evaluate, fetch, plant_faults, report, show


def main(arguments: Sequence[str] | None = None) -> int:
    options = _parser().parse_args(arguments)
    try:
        options.command(options)
    except CannotContinue as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except FileNotFoundError as error:
        print(f"error: {error.filename} is not there. Check the folder you gave.", file=sys.stderr)
        return 1
    except PermissionError as error:
        print(f"error: No permission for {error.filename}. Allow it, or use another folder.", file=sys.stderr)
        return 1
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Ask a document model about page pictures and score it.")
    commands = parser.add_subparsers(required=True)

    book = commands.add_parser("check-book", help="check one scanned book and say if it can go to a marker")
    book.set_defaults(command=check_book)
    book.add_argument("pdf", type=Path, help="the file from the scanner")
    book.add_argument("--reader", choices=MODELS, default="patram-4bit", help="default: %(default)s")

    get = commands.add_parser("fetch", help="download the documents and draw the pictures of a set")
    get.add_argument(
        "--renew", action="store_true", help="accept pictures that differ from the recorded ones"
    )
    get.set_defaults(command=fetch)

    books = commands.add_parser("check", help="check scanned books and print what was caught")
    books.set_defaults(command=check)
    books.add_argument("--reader", action="append", choices=MODELS, help="default: all recorded")

    faults = commands.add_parser("plant", help="make the scans of a set from its pages.json")
    faults.set_defaults(command=plant_faults)
    faults.add_argument("--seed", type=int, required=True, help="the same seed plants the same faults")

    screen = commands.add_parser("show", help="write what was found in one scan as an HTML file")
    screen.set_defaults(command=show, live=False)
    screen.add_argument("--reader", action="append", choices=MODELS, help="default: the first recorded")

    table = commands.add_parser("evaluate", help="print the result table from the recorded answers")
    for command in (books, table):
        command.add_argument(
            "--live",
            action="store_true",
            help="ask the readers now for every answer that is not recorded",
        )
    table.set_defaults(command=evaluate)
    page = commands.add_parser("report", help="write the results as one HTML file")
    page.set_defaults(command=report, live=False)
    for command in (table, page):
        command.add_argument("--reader", action="append", choices=IDENTITIES, help="default: all recorded")
    for command in (books, table, page):
        command.add_argument(
            "--price-per-hour", type=float, help="price of the machine the answers were recorded on"
        )
    for command in (get, faults, books, screen, table, page):
        command.add_argument("set", type=Path, help="folder with documents.json and cases or scans")
    screen.add_argument("scan", help="the id of one scan of the set")
    return parser
