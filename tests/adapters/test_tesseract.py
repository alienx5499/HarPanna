from pathlib import Path

import pytest

from pagereader.adapters.pictures import PictureFolder
from pagereader.adapters.tesseract import PageNumberOcr, surest_number
from pagereader.domain.answers import Question
from pagereader.domain.errors import CannotContinue

HEADING = "level\tpage\tblock\tpar\tline\tword\tleft\ttop\twidth\theight\tconf\ttext"


def found(*words: tuple[float, str]) -> list[str]:
    return [HEADING, *(f"5\t1\t1\t1\t1\t1\t0\t0\t9\t9\t{sure}\t{text}" for sure, text in words)]


def test_the_surest_short_number_wins() -> None:
    assert surest_number(found((91.5, "7"), (62.0, "12"), (99.0, "2018"), (-1, ""))) == ("7", 91.5)


def test_unsure_numbers_count_as_nothing() -> None:
    assert surest_number(found((59.9, "7"))) is None


def test_it_cannot_say_how_likely_a_given_answer_is(tmp_path: Path) -> None:
    with pytest.raises(CannotContinue, match="given"):
        PageNumberOcr(PictureFolder(tmp_path)).ask("picture", Question("Which page?", 12, given="7"))
