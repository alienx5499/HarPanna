# /// script
# requires-python = ">=3.15"
# dependencies = ["jinja2==3.1.6", "pillow==13.0.0"]
# ///
"""uv run test_build.py: the page builds when all is there, and stops when one thing is not."""

import json
import re
import shutil
import tempfile
from pathlib import Path

import build
from PIL import Image
from recorded import NUMBER

HOLD = '<h1>Hold this book. Check page 14.</h1><button class="open" data-found>Page 14</button>\n'
HOLD += "<p>A reason.</p>"
READY = "<h1>This book can go to a marker.</h1>"


def filled(value):
    if isinstance(value, dict):
        return {key: filled(each) for key, each in value.items()}
    if isinstance(value, list):
        return [filled(each) for each in value]
    return 200 if value is None else value


def stops_with(text: str) -> None:
    try:
        build.build(draft=False)
    except SystemExit as stop:
        assert text in str(stop), stop
    else:
        raise AssertionError(f"should have stopped because of {text}")


def mark_of_hero(page: str) -> str:
    """What follows the name of the picture. Browsers keep the file until this changes."""
    return re.search(r"img/hero-960\.avif(\S*) 960w", page)[1]


def record(data: Path, document: str, said: list[str]) -> None:
    """Answers of Patram to one book. The first page has an empty strip, so nothing was asked there."""
    strips = {f"{document}/{place} 0-0.26": {"sha256": f"strip {place}"} for place in range(2, len(said) + 2)}
    strips[f"{document}/1 0-0.26"] = {"sha256": "empty paper"}
    answers = [
        {
            "reader": "patram",
            "picture": f"strip {place}",
            "question": NUMBER.text,
            "limit": NUMBER.limit,
            "text": text,
            "tokens": [[text, 0.9], ["", 0.9]],
            "seconds": 1.067,
            "stopped": True,
        }
        for place, text in enumerate(said, start=2)
    ]
    (data / "answers").mkdir(parents=True, exist_ok=True)
    pages = {document: {"pages": [[None, ""], *([1, ""] for _ in said)]}}
    (data / "pages.json").write_text(json.dumps(pages), encoding="utf-8")
    (data / "pictures.json").write_text(json.dumps(strips), encoding="utf-8")
    (data / "answers/patram-4bit.jsonl").write_text("\n".join(map(json.dumps, answers)), encoding="utf-8")


numbers = filled(json.loads((build.HERE / "numbers.json").read_text(encoding="utf-8")))
numbers["find"]["data"] = "data"
document = numbers["find"]["document"]
read_right = [*map(str, range(2, 13)), "13", "13.", "none"]
with tempfile.TemporaryDirectory() as folder:
    here = Path(folder) / "site"
    shutil.copytree(build.HERE / "parts", here / "parts")
    for file in (build.HERE / "page.html", *build.HERE.glob("*.css")):
        shutil.copy(file, here)
    (Path(folder) / "docs").mkdir()
    shutil.copy(build.HERE / "../docs/logo.svg", Path(folder) / "docs")
    build.HERE = here
    files = [
        numbers["links"]["write_up"],
        *(numbers["video"][kind] for kind in ("file", "poster", "captions")),
    ]
    drawn = [f"img/{name}-960.avif" for name in ("hero", "problem", "misses")]
    files += [*drawn, "img/layers.json", "img/ground.avif"]
    for book in numbers["books"]:
        name = Path(book["screen"]).stem
        files += [book["screen"], f"img/screen-{name}-960.avif", f"img/phone-screen-{name}-720.avif"]
    for file in files:
        (here / file).parent.mkdir(exist_ok=True)
        (here / file).write_text(HOLD if "held" in file or "swapped" in file else READY, encoding="utf-8")
    for file in drawn:
        Image.new("RGB", (96, 54), "white").save(here / file)

    def write() -> None:
        (here / "numbers.json").write_text(json.dumps(numbers), encoding="utf-8")

    write()
    record(here / "data", document, read_right)
    page = build.build(draft=False)
    assert 'class="gap"' not in page and "Check page 14." in page and "A reason." in page
    assert f'<a href="{numbers["links"]["film"]}">Watch in 4K on YouTube</a>' in page
    assert page.count('<div class="loader" aria-hidden="true"><svg') == 1 and 'src="loader.js"' in page
    assert re.fullmatch(r"\?v=[0-9a-f]{8}", mark_of_hero(page))
    assert "img/hero-960.avif?v=" in re.search(r'<link rel="preload"[^>]*href="([^"]*)', page)[1]
    assert 'rel="stylesheet"' not in page  # The styles are in the page, so nothing holds up the first paint.
    assert re.search(r'url\("img/ground\.avif\?v=[0-9a-f]{8}"\)', page)
    assert not re.search(r"<img[^>]* srcset=", page)  # The large size waits for the small one.
    Image.new("RGB", (96, 54), "black").save(here / "img/hero-960.avif")
    assert mark_of_hero(build.build(draft=False)) != mark_of_hero(page)
    assert (
        "Page 1, nothing in the top strip" in page and "with a probability of 0.81, in 1.07 seconds" in page
    )

    record(here / "data", document, ["12" if place == 11 else said for place, said in enumerate(read_right)])
    stops_with("it read [12, 13]")
    (here / "data/answers/patram-4bit.jsonl").rename(here / "data/answers/away.jsonl")
    stops_with("file data/answers/patram-4bit.jsonl")
    assert "Draft: the numbers under the pages are my labels." in build.build(draft=True)
    record(here / "data", document, read_right)

    for late in (numbers["links"]["write_up"], numbers["video"]["file"]):
        (here / late).unlink()
    without = build.build(draft=False)
    assert "<video" not in without and "not on this page yet" in without and ">Write-up</a>" not in without

    numbers["speed"]["seconds_95"]["official"] = None
    write()
    stops_with("speed.seconds_95.official")
    assert 'title="speed.seconds_95.official"' in build.build(draft=True)

    numbers["speed"]["seconds_95"]["official"] = 1
    write()
    (here / "books/ready.html").write_text(HOLD, encoding="utf-8")
    stops_with("books/ready.html should be a result screen with held = False")
    (here / "books/ready.html").write_text(
        READY + "Names and roll numbers are not covered.", encoding="utf-8"
    )
    stops_with("shows names")
print("fine")
