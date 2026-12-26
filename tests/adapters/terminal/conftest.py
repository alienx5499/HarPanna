import pytest

from pagereader.adapters.terminal import app, every_page, result, what_was_read
from tests.adapters.terminal.on_screen import PagesView


@pytest.fixture(autouse=True)
def screens_without_large_pictures(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAGEREADER_NO_SPLASH", "1")
    monkeypatch.delenv("NO_COLOR", raising=False)
    for each in (app, every_page, result, what_was_read):
        monkeypatch.setattr(each, "PagesView", PagesView)
