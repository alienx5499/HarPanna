"""Command line. It only connects the parts."""

import argparse
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import timedelta
from functools import partial
from pathlib import Path

from .adapters.answers import AnswerFile, Recorded, Recording, open_to_record
from .adapters.case_files import load_cases, load_documents, load_pins, save_pins
from .adapters.documents import download
from .adapters.models import MODELS, open_model
from .adapters.pictures import PictureFolder, draw
from .adapters.result_table import as_text, tallies_as_text
from .adapters.results_page import results_page
from .adapters.scan_files import load_scans
from .adapters.tesseract import PageNumberOcr, check_version
from .application.book_check import ask_all, questions, read_scan
from .application.evaluation import Outcome, Row, Tally, ask_each, measure, rows
from .application.preparation import attempt_all, prepare_picture
from .application.readers import Reader
from .domain import checks
from .domain.answers import Question
from .domain.books import CheckedScan
from .domain.errors import CannotContinue
from .domain.pages import Region
from .domain.questions import views

LOCAL = Path("local")
"""Documents, pictures, models and result pages. Nothing in here belongs in the repository."""
DOCUMENTS = LOCAL / "documents"
PICTURES = PictureFolder(LOCAL / "pictures")
IDENTITIES = {name: model.identity for name, model in MODELS.items()} | {"tesseract": PageNumberOcr.identity}
LEAST_SURE = {"patram-4bit": 0.5}
"""How sure a reader must be of a yes. Fixed before the tests: the 4-bit copy says yes too easily."""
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


def check(options: argparse.Namespace) -> None:
    scans, pins = load_scans(options.set), load_pins(options.set)
    wanted = questions(scans, pins)
    tallies: dict[tuple[str, str], Tally] = {}
    for name in _names(options):
        reader = _complete(name, wanted, options)
        readings = [read_scan(scan, pins, reader, LEAST_SURE.get(name, 0)) for scan in scans]
        for way, find in WAYS.items():
            checked = [
                CheckedScan(scan, read, find(read)) for scan, read in zip(scans, readings, strict=True)
            ]
            tallies[name, way] = measure(checked)
    print(tallies_as_text(tallies))


def evaluate(options: argparse.Namespace) -> None:
    print(as_text(_rows(_results(options)), options.price_per_hour))


def report(options: argparse.Namespace) -> None:
    results = _results(options)
    file = LOCAL / f"{options.set.name}.html"
    file.parent.mkdir(exist_ok=True)
    file.write_text(results_page(options.set.name, _rows(results), results, PICTURES, options.price_per_hour))
    print(file)


def _results(options: argparse.Namespace) -> dict[str, list[Outcome]]:
    cases = load_cases(options.set)
    pins = load_pins(options.set)
    results: dict[str, list[Outcome]] = {}
    for name in _names(options):
        with _reader(name, _answers(name, options), options.live) as reader:
            results[name] = list(ask_each(cases, pins, reader))
    return results


def _rows(results: dict[str, list[Outcome]]) -> list[Row]:
    return [row for name, outcomes in results.items() for row in rows(name, outcomes)]


def _names(options: argparse.Namespace) -> list[str]:
    names = options.reader or sorted(file.stem for file in (options.set / "answers").glob("*.jsonl"))
    if not names:
        raise CannotContinue(f"{options.set} has no recorded answers. Add --live and a --reader.")
    return names


def _answers(name: str, options: argparse.Namespace) -> AnswerFile:
    file = options.set / "answers" / f"{name}.jsonl"
    return open_to_record(file) if options.live else AnswerFile(file)


@contextmanager
def _reader(name: str, file: AnswerFile, live: bool) -> Iterator[Reader]:
    if not live:
        yield Recorded(IDENTITIES[name], file)
    elif name in MODELS:
        with open_model(MODELS[name], LOCAL / "models" / name, PICTURES) as model:
            yield Recording(model, file)
    else:
        check_version()
        yield Recording(PageNumberOcr(PICTURES), file)


def _complete(name: str, wanted: Sequence[tuple[str, Question]], options: argparse.Namespace) -> Recorded:
    """A recording with every wanted answer. With --live the missing ones are asked now."""
    file = _answers(name, options)
    recorded = Recorded(IDENTITIES[name], file)
    missing = recorded.missing(wanted)
    if not options.live:
        if missing:
            raise CannotContinue(
                f"{len(missing)} of {len(wanted)} answers by {name} are missing from {file.file}. "
                f"Record them with `check --live --reader {name}`, which asks only what is missing."
            )
    elif missing:
        absent = {picture for picture, _ in missing if picture not in PICTURES}
        if absent:
            raise CannotContinue(
                f"{len(absent)} pictures are not on this machine. Run `fetch` on this set first."
            )
        _say(f"{len(wanted) - len(missing)} of {len(wanted)} answers by {name} are recorded.")
        with _reader(name, file, live=True) as reader:
            ask_all(missing, reader, partial(_tell, of=len(missing)))
    else:
        _say(f"All {len(wanted)} answers by {name} are recorded. To ask again, move {file.file} away.")
    return recorded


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
    for command in (get, books, table, page):
        command.add_argument("set", type=Path, help="folder with documents.json and cases or scans")
    return parser
