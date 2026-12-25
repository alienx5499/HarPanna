"""The files of one evaluation set: documents.json, cases.jsonl and pictures.json."""

import json
from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..domain.answers import Question
from ..domain.cases import Case, Source
from ..domain.errors import CannotContinue
from ..domain.handwriting import Hand
from ..domain.pages import Document, Pin, Region
from .json_lines import read_each, replace_file


def load_documents(folder: Path) -> list[Document]:
    entries = json.loads((folder / "documents.json").read_text(encoding="utf-8"))
    return [
        Document(Path(file).stem, entry["url"], entry["sha256"], tuple(entry.get("turns", ())))
        for file, entry in entries.items()
    ]


def load_cases(folder: Path) -> list[Case]:
    seen: set[str] = set()

    def parse(entry: dict[str, Any]) -> Case:
        if entry["id"] in seen:
            raise CannotContinue(f"{entry['id']} is used twice")
        seen.add(entry["id"])
        return Case(
            id=entry["id"],
            group=entry["group"],
            regions=tuple(Region(document, page, tuple(band)) for document, page, band in entry["regions"]),
            question=Question(entry["question"], entry["limit"], entry.get("given")),
            truth=entry["truth"],
            source=Source(entry["source"]),
        )

    file = folder / "cases.jsonl"
    cases = read_each(file, parse)
    if not cases:
        raise CannotContinue(f"{file} has no cases.")
    return cases


def load_pins(folder: Path) -> dict[str, Pin]:
    """What each picture is recorded as. Written by `fetch`, so answers replay without any picture."""
    file = folder / "pictures.json"
    pins = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    return {
        key: Pin(pin["sha256"], pin["look"], Hand(**pin["hand"]) if "hand" in pin else None)
        for key, pin in pins.items()
    }


def save_pins(folder: Path, pins: Mapping[str, Pin]) -> None:
    entries = {
        key: {name: value for name, value in asdict(pin).items() if value is not None}
        for key, pin in pins.items()
    }
    replace_file(folder / "pictures.json", json.dumps(entries, indent=1) + "\n")
