# /// script
# requires-python = ">=3.15"
# dependencies = ["jinja2==3.1.6", "pillow==13.0.0"]
# ///
"""Writes index.html from page.html and numbers.json.

uv run build.py           stops when a value or a file that the page shows is not there yet
uv run build.py --draft   marks every gap on the page instead
"""

import json
import re
import sys
from base64 import b64encode
from functools import cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import recorded
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup
from PIL import Image

HERE = Path(__file__).parent
gaps: list[str] = []


class Gap:
    """A value of numbers.json that is still null. Showing it puts its name on the list of gaps."""

    def __init__(self, name: str):
        self.name = name

    def __html__(self) -> str:
        gaps.append(self.name)
        return Markup('<mark class="gap" title="{}">{}</mark>').format(self.name, self.name.split(".")[-1])

    __str__ = __html__


def with_gaps(value, name=""):
    if value is None:
        return Gap(name)
    if isinstance(value, dict):
        return {key: with_gaps(each, f"{name}.{key}".strip(".")) for key, each in value.items()}
    if isinstance(value, list):
        return [with_gaps(each, f"{name}[{index}]") for index, each in enumerate(value)]
    return value


def is_gap(value) -> bool:
    return isinstance(value, Gap)


def address(value) -> str:
    """For href, where a mark would break the tag."""
    if not is_gap(value):
        return value
    gaps.append(value.name)
    return "#"


def has(file: str) -> bool:
    if (HERE / file).exists():
        return True
    gaps.append(f"file {file}")
    return False


def widths(name: str) -> list[int]:
    """The sizes in which a picture is there."""
    found = sorted(int(file.stem.rsplit("-", 1)[1]) for file in (HERE / "img").glob(f"{name}-*.avif"))
    if not found:
        gaps.append(f"file img/{name}-*.avif")
    return found or [960]


def blurred(name: str) -> str:
    """The picture 48 pixels wide, as part of the page. It shows until the large one is there."""
    small = BytesIO()
    file = HERE / "img" / f"{name}-{widths(name)[0]}.avif"
    if file.exists():
        with Image.open(file) as picture:
            picture.convert("RGB").resize((48, 27), Image.Resampling.LANCZOS).save(small, "WEBP", quality=40)
    return "data:image/webp;base64," + b64encode(small.getvalue()).decode()


def is_there(file: str) -> bool:
    """For what the page can do without: the film and the write-up."""
    return (HERE / file).exists()


def readings(find: dict, draft: bool) -> list[recorded.Read]:
    """What Patram read on each page of the book in the check, if the words of the page still fit it."""
    data = HERE / find["data"]
    if not has(str(recorded.answer_file(Path(find["data"])))):
        return recorded.labels(data, find["document"])
    read = recorded.answers(data, find["document"])
    said = [read[page - 1].number for page in find["pages"]]
    if not draft and said != [find["printed"]] * 2:
        sys.exit(
            f"The page says that Patram read {find['printed']} on both pages {find['pages']}, "
            f"but it read {said}."
        )
    return read


def screen(book: dict) -> dict | None:
    """What the result screen itself says, so that this page cannot say something else."""
    if not has(book["screen"]):
        return None
    html = (HERE / book["screen"]).read_text(encoding="utf-8")
    if "Names and roll numbers are not covered" in html:
        sys.exit(f"{book['screen']} shows names and roll numbers. Make it again with masks.")
    verdict = re.search(r"<h1>(.+?)</h1>", html, re.S)
    finding = re.search(r'<button class="open"[^>]* data-found.*?>(.+?)</button>\s*<p>(.+?)</p>', html, re.S)
    if not verdict or bool(finding) != book["held"]:
        sys.exit(f"{book['screen']} should be a result screen with held = {book['held']}, but it is not.")
    return {"verdict": Markup(verdict[1]), "reason": Markup(finding[2]) if finding else None}


def logo(box: str) -> Markup:
    """The logo as part of the page, so that the style sheet can colour its shapes."""
    drawing = (HERE / "../docs/logo.svg").read_text(encoding="utf-8")
    return Markup(
        re.sub(
            r"<svg.*?>",
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}" aria-hidden="true">',
            drawing,
        ).replace("\n", "")
    )


def icon(drawing: str) -> str:
    return "data:image/svg+xml;base64," + b64encode(drawing.encode()).decode()


def inside(file: str) -> str:
    """The captions as part of the page. A browser does not load them from a file of their own on the disk."""
    return "data:text/vtt;base64," + b64encode((HERE / file).read_bytes()).decode()


def styles(file: str) -> Markup:
    """A style sheet as part of the page, so that the first paint waits for one file only."""
    return Markup((HERE / file).read_text(encoding="utf-8"))


def with_marks(html: str) -> str:
    """Adds a mark of its content to the address of each file. Browsers keep a file until its mark changes."""

    @cache
    def mark(file: str) -> str:
        there = HERE / file
        return f"{file}?v={sha256(there.read_bytes()).hexdigest()[:8]}" if there.is_file() else file

    return re.sub(
        r"""(?<=["'\s])(?:(?:img|video)/[\w/.-]+|[\w-]+\.(?:css|js))(?=["'\s])""",
        lambda found: mark(found[0]),
        html,
    )


def typed_digits(page: str) -> list[str]:
    """Numbers in the text of page.html. All of them belong in numbers.json, only names like F1 stay."""
    text = re.sub(r"\{#.*?#\}|\{%.*?%\}|\{\{.*?\}\}", " ", page, flags=re.S)
    text = re.sub(r"<svg.*?</svg>|<[^>]*>|&#?\w+;|4-bit|F1", " ", text, flags=re.S)
    return re.findall(r"\S*\d\S*", text)


def build(draft: bool) -> str:
    gaps.clear()
    numbers = with_gaps(json.loads((HERE / "numbers.json").read_text(encoding="utf-8")))
    for part in (HERE / "page.html", *sorted((HERE / "parts").glob("*.html"))):
        if typed := typed_digits(part.read_text(encoding="utf-8")):
            sys.exit(f"{part.name} has numbers typed by hand: {', '.join(typed)}. Move them to numbers.json.")
    pages = Environment(
        loader=FileSystemLoader(HERE),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    pages.tests["gap"] = is_gap
    pages.globals["widths"] = widths
    pages.globals["blurred"] = blurred
    pages.filters["there"] = has
    pages.filters["is_there"] = is_there
    pages.filters["inside"] = inside
    pages.filters["icon"] = icon
    pages.filters["styles"] = styles
    html = pages.get_template("page.html").render(
        numbers,
        draft=draft,
        address=address,
        screen=screen,
        logo=logo,
        read=readings(numbers["find"], draft),
        layers=(HERE / "img/layers.json").read_text(encoding="utf-8"),
    )
    if gaps and not draft:
        sys.exit(
            "The page shows values that are not there yet:\n  "
            + "\n  ".join(dict.fromkeys(gaps))
            + "\nFill them in numbers.json, or add --draft to see the page with the gaps marked."
        )
    return with_marks(html)


if __name__ == "__main__":
    html = build(draft="--draft" in sys.argv[1:])
    (HERE / "index.html").write_text(html, encoding="utf-8")
    print(f"index.html written, {len(dict.fromkeys(gaps))} gaps")
    for gap in dict.fromkeys(gaps):
        print("  ", gap)
