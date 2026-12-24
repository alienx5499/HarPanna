from pathlib import Path

import pytest

from pagereader.cli import main

RECORDED = Path(__file__).parents[1] / "data" / "page-streams"


def test_the_baselines_are_scored_from_recorded_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)  # no pictures here, as in a fresh clone
    assert main(["evaluate", str(RECORDED), "--reader", "page-shape"]) == 0
    printed = capsys.readouterr().out
    assert "page-shape: F1 0." in printed
    assert "calling every page new: F1 0.545" in printed
