"""Colours of the terminal screens. Text and background stay the terminal's own, so both read on any of them.

Mint (primary) says "you are here", coral (error) "look here", green (success) is for a good book only, and
the grey (secondary) is for what is less important.
"""

from dataclasses import replace

from textual.theme import BUILTIN_THEMES

DARK = replace(
    BUILTIN_THEMES["ansi-dark"],
    name="on-dark",
    primary="#52ffd0",
    error="#ff7a6b",
    success="#2fbf7f",
    secondary="#8b95a1",
)
LIGHT = replace(
    BUILTIN_THEMES["ansi-light"],
    name="on-light",
    primary="#007a5e",
    error="#c0392b",
    success="#17724a",
    secondary="#656c76",
)
"""Darker steps of the same colours, each at least 4.5 to 1 on white."""
