"""What Patram read on each page of one book, out of the recorded answers in ../data.

How an answer becomes a page number, and how sure it is, are the rules of the program itself.
"""

import json
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.append(str(Path(__file__).parent / "../src"))

from pagereader.adapters.answers import AnswerFile
from pagereader.domain.questions import NUMBER, page_number


class Read(NamedTuple):
    number: int | None
    probability: float | None = None
    seconds: float | None = None
    asked: bool = True


def answer_file(data: Path) -> Path:
    return data / "answers/patram-4bit.jsonl"


def labels(data: Path, document: str) -> list[Read]:
    """The printed numbers as they were labelled. They only stand in for the answers in a draft."""
    pages = json.loads((data / "pages.json").read_text(encoding="utf-8"))[document]["pages"]
    return [Read(number) for number, _ in pages]


def answers(data: Path, document: str) -> list[Read]:
    pictures = json.loads((data / "pictures.json").read_text(encoding="utf-8"))
    recorded = AnswerFile(answer_file(data)).answers
    said = {picture: answer for (_, picture, question), answer in recorded.items() if question == NUMBER}
    strips = [
        pictures[f"{document}/{place} 0-0.26"]["sha256"]
        for place, _ in enumerate(labels(data, document), start=1)
    ]
    # Nothing is asked about a strip without ink.
    return [
        Read(None, asked=False)
        if strip == "empty paper"
        else Read(page_number(said[strip]), round(said[strip].probability, 2), round(said[strip].seconds, 2))
        for strip in strips
    ]
