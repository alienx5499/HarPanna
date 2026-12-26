"""The way from the screens to the terminal, for terminals that can show pictures."""

import array
import fcntl
import sys
import termios
from typing import TYPE_CHECKING, cast

from textual.drivers.linux_driver import LinuxDriver

if TYPE_CHECKING:
    from .app import BookApp

USUAL = 10, 20
"""Pixels of a cell when the terminal does not tell."""


def cell() -> tuple[int, int]:
    """Pixels of one cell now, across and down."""
    size = array.array("H", [0] * 4)
    fcntl.ioctl(sys.__stderr__ or 2, termios.TIOCGWINSZ, size)
    rows, columns, width, height = size
    return (width // columns, height // rows) if rows and columns and width and height else USUAL


class PictureDriver(LinuxDriver):
    def write(self, data: str) -> None:
        super().write(cast("BookApp", self._app).pictures.sent(data))

    def stop_application_mode(self) -> None:
        super().write(cast("BookApp", self._app).pictures.close())
        super().stop_application_mode()
