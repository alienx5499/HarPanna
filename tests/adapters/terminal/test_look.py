"""Every text can be read on the surface it stands on."""

import pytest
from textual.color import Color

from pagereader.adapters.terminal.look import DARK, INK_ON_PAPER, LIGHT, PAPER, WHITE_PAPER, theme

READABLE = 4.5
"""The contrast that WCAG 2.2 asks for text of this size."""


def contrast(one: Color, other: Color) -> float:
    def light(colour: Color) -> float:
        parts = (
            part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in colour.normalized
        )
        return sum(share * part for share, part in zip((0.2126, 0.7152, 0.0722), parts, strict=True))

    darker, lighter = sorted((light(one), light(other)))
    return (lighter + 0.05) / (darker + 0.05)


@pytest.mark.parametrize("behind", [DARK, "#030b16", "#1e1e1e", "#000000", LIGHT, "#faf4ed"])
@pytest.mark.parametrize(
    ("words", "surface"),
    [
        ("primary", "behind"),
        ("primary", "chosen"),
        ("error", "behind"),
        ("error", "chosen"),
        ("secondary", "behind"),
        ("secondary", "bar"),
    ],
)
def test_the_colours_of_the_words(behind: str, words: str, surface: str) -> None:
    made = theme(behind)
    under = behind if surface == "behind" else made.variables[surface]
    assert contrast(Color.parse(getattr(made, words)), Color.parse(under)) >= READABLE


@pytest.mark.parametrize("paper", [PAPER, WHITE_PAPER])
def test_the_ink_on_the_paper(paper: str) -> None:
    assert contrast(Color.parse(INK_ON_PAPER), Color.parse(paper)) >= READABLE


@pytest.mark.parametrize(("behind", "dark"), [(DARK, True), (LIGHT, False), (None, True)])
def test_the_bar_is_the_background_moved_a_little(behind: str | None, dark: bool) -> None:
    made = theme(behind)
    assert made.dark == dark
    under, bar, chosen = (Color.parse(each) for each in (behind or DARK, *_surfaces(made.variables)))
    assert 0 < abs(bar.brightness - under.brightness) < abs(chosen.brightness - under.brightness) < 0.15


def _surfaces(variables: dict[str, str]) -> tuple[str, str]:
    return variables["bar"], variables["chosen"]
