"""The name of the program, drawn in when it starts. Any key or click skips it."""

from collections.abc import Mapping

from textual.screen import Screen


def wanted(width: int, height: int, environment: Mapping[str, str]) -> bool:
    """Not in CI, not when it is switched off, and not in a terminal too small for the lettering."""
    raise NotImplementedError


class Splash(Screen[None]):
    """Plays the lettering, shows the caption below it, and leaves by itself."""

    def __init__(self, caption: str) -> None:
        super().__init__()
        self._caption = caption
