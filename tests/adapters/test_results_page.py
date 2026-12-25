from pathlib import Path

from pagereader.adapters.pictures import PictureFolder
from pagereader.adapters.results_page import results_page
from pagereader.application.evaluation import Outcome, rows
from pagereader.domain.answers import Answer, Question, Token
from pagereader.domain.cases import Case, Source, Verdict
from pagereader.domain.pages import Picture, Region


def outcome(name: str, verdict: Verdict) -> Outcome:
    question = Question("Which <page>?", 12)
    case = Case(name, "maths", (Region("maths", 1),), question, "7", Source.LABEL)
    return Outcome(case, f"picture-{name}", Answer("<8>", (Token("<8>", 0.5),), 1.0, True), verdict)


def page(folder: Path) -> str:
    pictures = PictureFolder(folder)
    pictures.keep(Picture("picture-kept", b"png", ""))
    results = {
        "model": [outcome(n, Verdict.WRONG) for n in ("kept", "gone")] + [outcome("ok", Verdict.RIGHT)]
    }
    return results_page("Numbers", rows("model", results["model"]), results, pictures, price_per_hour=2.0)


def test_every_failure_is_shown_with_its_question_answer_and_truth(tmp_path: Path) -> None:
    html = page(tmp_path)
    assert html.count("<article") == 2
    for text in ("Which &lt;page&gt;?", "&lt;8&gt;", "read by Claude", "50%"):
        assert text in html
    assert "<8>" not in html


def test_the_page_needs_no_other_file(tmp_path: Path) -> None:
    html = page(tmp_path)
    assert 'src="data:image/png;base64,cG5n"' in html
    assert "not on this machine" in html
    assert not any(text in html for text in ("http:", "https:", "<script", "<link"))


def test_the_page_is_light_only_and_can_be_scrolled_by_keyboard(tmp_path: Path) -> None:
    html = page(tmp_path)
    assert "color-scheme: only light" in html
    assert not any(text in html for text in ("light-dark(", "prefers-color-scheme"))
    assert html.count("<img") == html.count('draggable="false"') == 1
    assert 'tabindex="0"' in html
    assert '<html lang="en">' in html
