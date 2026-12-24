"""Command line. It only connects the parts."""

import argparse
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import timedelta
from functools import partial
from pathlib import Path

from .adapters.answers import AnswerFile, Recorded, Recording, open_to_record
from .adapters.book_page import book_page
from .adapters.case_files import load_cases, load_documents, load_pins, save_pins
from .adapters.documents import download
from .adapters.masking import load_masks
from .adapters.models import MODELS, open_model
from .adapters.pictures import PictureFolder, draw
from .adapters.result_table import as_text, tallies_as_text
from .adapters.results_page import results_page
from .adapters.scan_files import load_books, load_scans, save_scans
from .adapters.tesseract import PageNumberOcr, check_version
from .application.book_check import ask_all, questions, read_scan
from .application.evaluation import Outcome, Row, Tally, ask_each, measure, pinned, rows
from .application.preparation import attempt_all, prepare_picture
from .application.readers import Reader
from .domain import checks
from .domain.answers import Question
from .domain.books import CheckedScan
from .domain.errors import CannotContinue
from .domain.pages import Region
from .domain.planting import plant
from .domain.questions import views

LOCAL = Path("local")
"""Documents, pictures, models and result pages. Nothing in here belongs in the repository."""
DOCUMENTS = LOCAL / "documents"
PICTURES = PictureFolder(LOCAL / "pictures")
IDENTITIES = {name: model.identity for name, model in MODELS.items()} | {"tesseract": PageNumberOcr.identity}
WAYS = {"all signals": checks.check, "page numbers only": checks.check_numbers}


def main(arguments: Sequence[str] | None = None) -> int:
    options = _parser().parse_args(arguments)
    try:
        options.command(options)
    except CannotContinue as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


def fetch(options: argparse.Namespace) -> None:
    attempt_all(load_documents(options.set), partial(download, folder=DOCUMENTS))
    pins = load_pins(options.set)
    prepare = partial(
        prepare_picture,
        pins=pins,
        kept=PICTURES,
        draw=partial(draw, documents=DOCUMENTS),
        keep=PICTURES.keep,
        renew=options.renew,
    )
    try:
        attempt_all(list(dict.fromkeys(_shown(options.set))), prepare)
    finally:
        save_pins(options.set, pins)


def _shown(folder: Path) -> list[tuple[Region, ...]]:
    """What must be drawn for a set: the views of its scans, or the regions of its cases."""
    if (folder / "scans.jsonl").exists():
        return [view.regions for scan in load_scans(folder) for place in views(scan) for view in place]
    return [case.regions for case in load_cases(folder)]


def plant_faults(options: argparse.Namespace) -> None:
    save_scans(options.set, plant(load_books(options.set), options.seed))


def check(options: argparse.Namespace) -> None:
    scans, pins = load_scans(options.set), load_pins(options.set)
    wanted = questions(scans, pins)
    tallies: dict[tuple[str, str], Tally] = {}
    for name in _names(options):
        reader = _complete(name, wanted, options)
        readings = [read_scan(scan, pins, reader) for scan in scans]
        for way, find in WAYS.items():
            pairs = zip(scans, readings, strict=True)
            tallies[name, way] = measure([CheckedScan(scan, read, find(read)) for scan, read in pairs])
    print(tallies_as_text(tallies))


def show(options: argparse.Namespace) -> None:
    scan = next((scan for scan in load_scans(options.set) if scan.id == options.scan), None)
    if scan is None:
        raise CannotContinue(f"{options.set / 'scans.jsonl'} has no scan {options.scan}.")
    pins, name = load_pins(options.set), _names(options)[0]
    reader = _complete(name, questions([scan], pins), options)
    readings = read_scan(scan, pins, reader)
    checked = CheckedScan(scan, readings, checks.check(readings))
    _write(scan.id, book_page(scan.id, checked, DOCUMENTS, load_masks(options.set / "masks.json")))


def evaluate(options: argparse.Namespace) -> None:
    print(as_text(_rows(_results(options)), options.price_per_hour))


def report(options: argparse.Namespace) -> None:
    results = _results(options)
    name = options.set.name
    _write(name, results_page(name, _rows(results), results, PICTURES, options.price_per_hour))


def _write(name: str, html: str) -> None:
    # Only the last part of the name, so no page picture can end up outside the local folder.
    file = LOCAL / f"{Path(name).name}.html"
    file.parent.mkdir(exist_ok=True)
    file.write_text(html, encoding="utf-8")
    print(file)


def _results(options: argparse.Namespace) -> dict[str, list[Outcome]]:
    cases, pins = load_cases(options.set), load_pins(options.set)
    wanted = list(dict.fromkeys((pinned(case.regions, pins).sha256, case.question) for case in cases))
    return {name: list(ask_each(cases, pins, _complete(name, wanted, options))) for name in _names(options)}


def _rows(results: dict[str, list[Outcome]]) -> list[Row]:
    return [row for name, outcomes in results.items() for row in rows(name, outcomes)]


def _names(options: argparse.Namespace) -> list[str]:
    names = options.reader or sorted(file.stem for file in (options.set / "answers").glob("*.jsonl"))
    if not names:
        raise CannotContinue(f"{options.set} has no recorded answers. Add --live and a --reader.")
    return names


def _complete(name: str, wanted: Sequence[tuple[str, Question]], options: argparse.Namespace) -> Recorded:
    """A recording with every wanted answer. With --live the missing ones are asked now."""
    place = options.set / "answers" / f"{name}.jsonl"
    file = open_to_record(place) if options.live else AnswerFile(place)
    recorded = Recorded(IDENTITIES[name], file)
    missing = recorded.missing(wanted)
    if missing and not options.live:
        raise CannotContinue(
            f"{len(missing)} of {len(wanted)} answers by {name} are missing from {place}. "
            f"Add `--live --reader {name}` to record them. It asks only what is missing."
        )
    if options.live:
        _say(f"{len(wanted) - len(missing)} of {len(wanted)} answers by {name} are recorded in {place}.")
        if not missing:
            _say("Nothing is left to ask. Move that file away to ask everything again.")
            return recorded
        absent = {picture for picture, _ in missing if picture not in PICTURES}
        if absent:
            raise CannotContinue(
                f"{len(absent)} pictures are not on this machine. Run `fetch` on this set first."
            )
        with _live(name) as reader:
            ask_all(missing, Recording(reader, file), partial(_tell, of=len(missing)))
    return recorded


@contextmanager
def _live(name: str) -> Iterator[Reader]:
    if name in MODELS:
        with open_model(MODELS[name], LOCAL / "models" / name, PICTURES) as model:
            yield model
    else:
        check_version()
        yield PageNumberOcr(PICTURES)


def _tell(done: int, seconds_left: float, of: int) -> None:
    if done % 10 == 0 or done == of:
        _say(f"{done} of {of} asked, {timedelta(seconds=round(seconds_left))} left")


def _say(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Ask a document model about page pictures and score it.")
    commands = parser.add_subparsers(required=True)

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
        command.add_argument(
            "--price-per-hour", type=float, help="price of the machine the answers were recorded on"
        )
    for command in (get, faults, books, screen, table, page):
        command.add_argument("set", type=Path, help="folder with documents.json and cases or scans")
    screen.add_argument("scan", help="the id of one scan of the set")
    return parser
