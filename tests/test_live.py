"""Checks the real models against the recorded answers: uv run --extra mlx pytest -m live -s"""

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from pagereader.adapters.answers import AnswerFile, Recorded
from pagereader.adapters.case_files import load_cases, load_pins
from pagereader.adapters.models import MODELS, ModelReader, open_model
from pagereader.adapters.pictures import PictureFolder
from pagereader.domain.pages import picture_key

ROOT = Path(__file__).parents[1]
SET = ROOT / "data" / "page-numbers-2018"
PAGES = (
    "10-041_maths-01",
    "10-041_maths-14",
    "10-041_maths-20",
    "12-043_chemistry-05",
    "12-030_economics-03",
)
CLOSE = 0.05

pytestmark = pytest.mark.live


@pytest.fixture(scope="module", params=MODELS)
def model(request: pytest.FixtureRequest) -> Iterator[tuple[str, ModelReader]]:
    name: str = request.param
    pictures = PictureFolder(ROOT / "local" / "pictures")
    with open_model(MODELS[name], ROOT / "local" / "models" / name, pictures) as reader:
        yield name, reader


@pytest.mark.parametrize("page", PAGES)
def test_a_model_still_reads_the_page(model: tuple[str, ModelReader], page: str) -> None:
    name, reader = model
    case = next(case for case in load_cases(SET) if case.id == page)
    picture = load_pins(SET)[picture_key(case.regions)].sha256
    answer = reader.ask(picture, case.question)
    print(f"\n{name} {page}: {answer}")
    assert (answer.text, answer.stopped) == (case.truth, True)

    given = reader.ask(picture, replace(case.question, given=answer.text))
    assert given.probability == pytest.approx(answer.probability, abs=0.01)

    file = SET / "answers" / f"{name}.jsonl"
    if file.exists():
        recorded = Recorded(reader.identity, AnswerFile(file)).ask(picture, case.question)
        assert answer.text == recorded.text
        assert answer.probability == pytest.approx(recorded.probability, abs=CLOSE)


def test_several_pages_at_once_are_read_as_one_by_one(model: tuple[str, ModelReader]) -> None:
    _, reader = model
    cases, pins = {case.id: case for case in load_cases(SET)}, load_pins(SET)
    pictures = [pins[picture_key(cases[page].regions)].sha256 for page in PAGES]
    together = reader.ask_about(pictures, cases[PAGES[0]].question)
    for page, answer in zip(PAGES, together, strict=True):
        assert (answer.text, answer.stopped) == (cases[page].truth, True)
