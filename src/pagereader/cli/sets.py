"""The commands on a prepared set: a folder with documents.json and either cases or scans."""

import argparse
from functools import partial
from pathlib import Path

from ..adapters.book_page import book_page
from ..adapters.case_files import load_cases, load_documents, load_pins, save_pins
from ..adapters.documents import download
from ..adapters.masking import load_masks
from ..adapters.page_streams import breaks_as_text
from ..adapters.pictures import draw
from ..adapters.result_table import as_text, speeds_as_text, tallies_as_text
from ..adapters.results_page import results_page
from ..adapters.scan_files import load_books, load_scans, save_scans
from ..application.book_check import read_scan, rounds, shown
from ..application.evaluation import Outcome, Row, Tally, ask_each, measure, rows, speed
from ..application.preparation import attempt_all, pinned, prepare_picture
from ..domain import checks
from ..domain.books import CheckedScan
from ..domain.errors import CannotContinue
from ..domain.pages import Region
from ..domain.planting import plant
from ..domain.scores import Speed
from .answering import complete, recorded_readers
from .local import DOCUMENTS, PICTURES, draw_unless_empty, write_screen

WAYS = {"all signals": checks.check, "page numbers only": checks.check_numbers}


def fetch(options: argparse.Namespace) -> None:
    attempt_all(load_documents(options.set), partial(download, folder=DOCUMENTS))
    pins = load_pins(options.set)
    prepare = partial(
        prepare_picture,
        pins=pins,
        kept=PICTURES,
        draw=partial(draw_unless_empty if _has_scans(options.set) else draw, documents=DOCUMENTS),
        keep=PICTURES.keep,
        renew=options.renew,
    )
    try:
        attempt_all(list(dict.fromkeys(_drawn(options.set))), prepare)
    finally:
        save_pins(options.set, pins)


def _drawn(folder: Path) -> list[tuple[Region, ...]]:
    """What must be drawn for a set: the views of its scans, or the regions of its cases."""
    if _has_scans(folder):
        return [view.regions for view in shown(load_scans(folder))]
    return [case.regions for case in load_cases(folder)]


def _has_scans(folder: Path) -> bool:
    return (folder / "scans.jsonl").exists()


def plant_faults(options: argparse.Namespace) -> None:
    save_scans(options.set, plant(load_books(options.set), options.seed))


def check(options: argparse.Namespace) -> None:
    scans, pins = load_scans(options.set), load_pins(options.set)
    tallies: dict[tuple[str, str], Tally] = {}
    speeds: dict[str, Speed] = {}
    for name in _names(options):
        reader = complete(name, rounds(scans, pins), options.set, options.live)
        readings = [read_scan(scan, pins, reader) for scan in scans]
        speeds[name] = speed(scans, pins, reader)
        for way, find in WAYS.items():
            pairs = zip(scans, readings, strict=True)
            tallies[name, way] = measure([CheckedScan(scan, read, find(read)) for scan, read in pairs])
    print(tallies_as_text(tallies))
    print(f"\n{speeds_as_text(speeds, options.price_per_hour)}")


def show(options: argparse.Namespace) -> None:
    scan = next((scan for scan in load_scans(options.set) if scan.id == options.scan), None)
    if scan is None:
        raise CannotContinue(f"{options.set / 'scans.jsonl'} has no scan {options.scan}.")
    pins, name = load_pins(options.set), _names(options)[0]
    reader = complete(name, rounds([scan], pins), options.set, live=False)
    readings = read_scan(scan, pins, reader)
    checked = CheckedScan(scan, readings, checks.check(readings))
    write_screen(scan.id, book_page(scan.id, checked, DOCUMENTS, load_masks(options.set / "masks.json")))


def evaluate(options: argparse.Namespace) -> None:
    results = _results(options)
    print(as_text(_rows(results), options.price_per_hour))
    if breaks := breaks_as_text(results):
        print(f"\n{breaks}")


def report(options: argparse.Namespace) -> None:
    results = _results(options)
    name = options.set.name
    write_screen(name, results_page(name, _rows(results), results, PICTURES, options.price_per_hour))


def _results(options: argparse.Namespace) -> dict[str, list[Outcome]]:
    cases, pins = load_cases(options.set), load_pins(options.set)
    wanted = list(dict.fromkeys((pinned(case.regions, pins).sha256, case.question) for case in cases))
    return {
        name: list(ask_each(cases, pins, complete(name, [lambda _: wanted], options.set, options.live)))
        for name in _names(options)
    }


def _rows(results: dict[str, list[Outcome]]) -> list[Row]:
    return [row for name, outcomes in results.items() for row in rows(name, outcomes)]


def _names(options: argparse.Namespace) -> list[str]:
    return options.reader or recorded_readers(options.set)
