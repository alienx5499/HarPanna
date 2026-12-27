"""Writes the three result screens in books/ from the recorded answers. No model is needed.

Run with ../.venv/bin/python -B books.py

The page pictures have their names covered (masks.json of the set) and their small square codes (codes.json).
"""

import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.append(str(HERE / "../src"))
# ruff: noqa: E402 (the package is not installed for a script)

from pagereader.adapters.book_page import book_page
from pagereader.adapters.case_files import load_pins
from pagereader.adapters.masking import load_masks
from pagereader.adapters.scan_files import load_scans
from pagereader.application.book_check import rounds
from pagereader.application.checking import check_scan
from pagereader.cli.answering import complete

# Screen: the set and the scan in it.
SCREENS = {
    "ready": ("books-2026", "2026-12-028-political-science"),
    "swapped": ("books-2026", "2026-12-028-political-science-foreign-1"),
    "held": ("hindi-2026", "2026-10-002-hindi-core"),
}


def covered(masks: dict, codes: dict) -> dict:
    """The names and the codes of every document that has been looked at."""
    merged = {}
    for name, pages in masks.items():
        found = codes.get(name, {})
        merged[name] = {page: [*pages.get(page, ()), *found.get(page, ())] for page in {*pages, *found}}
    return merged


def screen(of: str, scan_id: str) -> str:
    folder = HERE / "../data" / of
    scan = next(scan for scan in load_scans(folder) if scan.id == scan_id)
    pins = load_pins(folder)
    reader = complete("patram-4bit", rounds([scan], pins), folder, live=False)
    masks = covered(load_masks(folder / "masks.json"), load_masks(HERE / "codes.json"))
    if bare := [s for s in scan.sheets if s.page > 1 and s.page not in masks[s.document]]:
        sys.exit(f"codes.json has no box for {bare[0].document}, page {bare[0].page}.")
    checked = check_scan(scan, pins, reader)
    return book_page(scan.id, checked, HERE / "../local/documents", masks, published=True)


if __name__ == "__main__":
    for name, (of, scan_id) in SCREENS.items():
        html = screen(of, scan_id)
        (HERE / f"books/{name}.html").write_text(html, encoding="utf-8")
        print(name, len(html))
