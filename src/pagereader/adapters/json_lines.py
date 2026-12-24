"""Files with one JSON object per line: readable in a diff, and a fault can name its line."""

import json
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from ..domain.errors import CannotContinue


def read_each[Entry](file: Path, parse: Callable[[dict[str, Any]], Entry]) -> list[Entry]:
    if not file.exists():
        raise CannotContinue(f"{file} is not there. Check the folder, and that the command fits this set.")
    # Not splitlines(): it also splits at characters that JSON leaves as they are inside a text.
    lines = file.read_text(encoding="utf-8").split("\n")
    if not lines[-1]:
        lines.pop()
    entries = []
    for number, line in enumerate(lines, start=1):
        try:
            entries.append(parse(json.loads(line)))
        except (KeyError, TypeError, ValueError, CannotContinue) as error:
            raise CannotContinue(f"{file} line {number} cannot be used: {error!r}") from error
    return entries


def replace_file(file: Path, text: str) -> None:
    """Write the whole file or nothing, so a stopped run never leaves half a file."""
    file.parent.mkdir(parents=True, exist_ok=True)
    draft = file.with_name(f"{file.name}.draft")
    draft.write_text(text, encoding="utf-8")
    draft.replace(file)


def write_each(file: Path, entries: Iterable[dict[str, Any]]) -> None:
    replace_file(file, "".join(json.dumps(entry, ensure_ascii=False) + "\n" for entry in entries))
