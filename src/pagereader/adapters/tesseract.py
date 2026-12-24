import re
import subprocess
import time
from collections.abc import Iterable
from io import BytesIO

from PIL import Image

from ..domain.answers import Answer, Question, Token
from ..domain.cases import NOTHING
from ..domain.errors import CannotContinue
from .pictures import PictureFolder

VERSION = "tesseract 5.5.4"
SIDE = 330
"""Printed page numbers sit in a top corner: this many pixels from the left or right edge."""
ENLARGE = 3
LEAST_SURE = 60


class PageNumberOcr:
    """The plain OCR baseline. It ignores the question and looks for a page number in both top corners."""

    identity = f"{VERSION}, both corners {SIDE} px wide, {ENLARGE}x, psm 11, digits, sure {LEAST_SURE}+"

    def __init__(self, pictures: PictureFolder) -> None:
        self._pictures = pictures

    def ask(self, picture: str, question: Question) -> Answer:
        if question.given:
            raise CannotContinue(
                "Tesseract cannot say how likely a given answer is. Leave it out of this set."
            )
        start = time.perf_counter()
        image = Image.open(self._pictures.file(picture)).convert("L")
        lines = [
            line
            for left in (0, image.width - SIDE)
            for line in _read(image.crop((left, 0, left + SIDE, image.height)))
        ]
        text, sure = surest_number(lines) or (NOTHING, 0)
        tokens = (Token(text, sure / 100),) if sure else ()
        return Answer(text, tokens, round(time.perf_counter() - start, 3), stopped=True)


def surest_number(lines: Iterable[str]) -> tuple[str, float] | None:
    """The number of one or two digits that Tesseract is most sure of, from its tab separated output."""
    words = [line.split("\t") for line in lines]
    numbers = [(w[11], float(w[10])) for w in words if len(w) == 12 and re.fullmatch(r"[0-9]{1,2}", w[11])]
    return max((n for n in numbers if n[1] >= LEAST_SURE), key=lambda n: (n[1], n[0]), default=None)


def _read(corner: Image.Image) -> list[str]:
    file = BytesIO()
    corner.resize((corner.width * ENLARGE, corner.height * ENLARGE), Image.Resampling.LANCZOS).save(
        file, "PNG"
    )
    options = ["--psm", "11", "-c", "tessedit_char_whitelist=0123456789", "tsv"]
    return _run("-", "-", *options, picture=file.getvalue()).splitlines()


def _run(*arguments: str, picture: bytes = b"") -> str:
    try:
        done = subprocess.run(["tesseract", *arguments], input=picture, capture_output=True, check=True)
    except FileNotFoundError:
        raise CannotContinue(
            f"Tesseract is not installed. This baseline was recorded with {VERSION}."
        ) from None
    except subprocess.CalledProcessError as error:
        raise CannotContinue(f"Tesseract failed: {error.stderr.decode().strip()}") from error
    return done.stdout.decode()


def check_version() -> None:
    found = _run("--version").splitlines()[0]
    if found != VERSION:
        raise CannotContinue(f"This machine has {found}, not {VERSION}. Update VERSION and record it again.")
