import pytest

from pagereader.adapters.terminal import result
from tests.adapters.terminal.on_screen import PagesView


@pytest.fixture(autouse=True)
def screens_without_pictures(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAGEREADER_NO_SPLASH", "1")
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setattr(result, "PagesView", PagesView)
