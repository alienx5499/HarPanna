from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from pagereader.adapters.models import Model
from pagereader.cli import answering


@pytest.fixture(autouse=True)
def no_programs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Neither a model nor Tesseract is started."""

    @contextmanager
    def opened(model: Model, *_: object) -> Iterator[SimpleNamespace]:
        yield SimpleNamespace(identity=model.identity)

    monkeypatch.setattr(answering, "open_model", opened)
    monkeypatch.setattr(answering, "check_version", lambda: None)


@pytest.mark.parametrize(("name", "identity"), answering.IDENTITIES.items())
def test_each_name_opens_the_reader_that_its_answers_are_recorded_under(name: str, identity: str) -> None:
    with answering._live(name) as reader:
        assert reader.identity == identity


def test_an_unknown_name_never_opens_another_reader() -> None:
    with pytest.raises(KeyError, match="nobody"), answering._live("nobody"):
        pass
