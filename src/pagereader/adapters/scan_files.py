"""The files about whole books: pages.json, read by eye, and scans.jsonl, made from it."""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ..domain.books import Fault, Planted, Scan, Sheet
from ..domain.errors import CannotContinue
from ..domain.pages import Damage
from ..domain.planting import Kind, KnownBook, KnownPage
from .json_lines import read_each, write_each


def load_books(folder: Path) -> list[KnownBook]:
    """The page table: the printed number and the kind of every page, in the order of the document."""
    file = folder / "pages.json"
    try:
        entries = json.loads(file.read_text(encoding="utf-8"))
        return [
            KnownBook(
                document=document,
                group=entry["group"],
                pages=tuple(KnownPage(number, Kind(kind)) for number, kind in entry["pages"]),
                real_fault=_planted(entry.get("real_fault")),
            )
            for document, entry in entries.items()
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise CannotContinue(f"{file} cannot be used: {error!r}") from error


def load_scans(folder: Path) -> list[Scan]:
    return read_each(folder / "scans.jsonl", _parsed)


def save_scans(folder: Path, scans: Iterable[Scan]) -> None:
    write_each(folder / "scans.jsonl", map(_entry, scans))


def _entry(scan: Scan) -> dict[str, Any]:
    return {
        "id": scan.id,
        "group": scan.group,
        **({"fault": scan.planted.fault, "place": scan.planted.place} if scan.planted else {}),
        "sheets": [[s.document, s.page, *([s.damage] if s.damage else [])] for s in scan.sheets],
    }


def _parsed(entry: dict[str, Any]) -> Scan:
    sheets = tuple(
        Sheet(document, page, *(Damage(name) for name in damage))
        for document, page, *damage in entry["sheets"]
    )
    return Scan(entry["id"], entry["group"], sheets, _planted(entry if "fault" in entry else None))


def _planted(entry: dict[str, Any] | None) -> Planted | None:
    return Planted(Fault(entry["fault"]), entry["place"]) if entry else None
