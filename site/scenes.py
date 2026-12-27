"""Makes the web sizes of the drawn pictures. Run with ../.venv/bin/python scenes.py

Takes each picture from ../../assets/final, or from ../../assets/named as long as the larger one is not there.
The result
screens come from shots/, where shoot.mjs puts them.
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = Path(__file__).parent
ASSETS, SHEETS = HERE / "../../assets", HERE / "../../video/film/assets/art"
OUT = HERE / "img"
WIDTHS = (960, 1280, 1920, 2880, 3840)  # 1280 is for phones, 2880 for laptops with a sharp screen.
PAPER = (244, 245, 247)  # The colour of the page itself, --paper in style.css.


def picture(name: str) -> Image.Image:
    larger = ASSETS / "final" / f"{name}.png"
    return Image.open(larger if larger.exists() else ASSETS / "named" / f"{name}.png").convert("RGB")


def on_paper(scene: Image.Image, top: int = 0) -> Image.Image:
    """Shifts the colours a little, so that the empty paper of the picture is the colour of the page.

    The paper is a strip at the left, a twentieth of the picture high. `top` counts in such strips.
    """
    high = scene.height // 20
    strip = scene.crop((0, top * high, scene.width // 3, (top + 1) * high))
    empty = np.median(np.asarray(strip).reshape(-1, 3), axis=0)
    shifted = np.asarray(scene, dtype=np.float32) * (np.array(PAPER) / empty)
    return Image.fromarray(shifted.clip(0, 255).astype(np.uint8))


def lay(
    room: Image.Image, sprite: str, box: tuple[int, int, int, int], above: list[tuple[int, int]] | None = None
) -> None:
    """Lays a paper from the film into a room, with a short shade. Places are in pixels of a room 1672 wide.

    What is not above the line `above` stays behind the thing that is drawn there.
    """
    size = room.width / 1672
    left, top, wide, tall = (round(each * size) for each in box)
    paper = Image.open(SHEETS / f"{sprite}.png").convert("RGBA").resize((wide, tall), Image.LANCZOS)
    layer, shade = Image.new("RGBA", room.size), Image.new("L", room.size)
    layer.paste(paper, (left, top))
    shade.paste(
        paper.getchannel("A").point(lambda value: value * 0.6),
        (left - round(7 * size), top + round(7 * size)),
    )
    shade, shape = shade.filter(ImageFilter.GaussianBlur(2 * size)), layer.getchannel("A")
    if above:
        seen = Image.new("L", room.size)
        line = [(x * size, y * size) for x, y in above]
        ImageDraw.Draw(seen).polygon([*line, (line[-1][0], 0), (line[0][0], 0)], fill=255)
        shade, shape = ImageChops.multiply(shade, seen), ImageChops.multiply(shape, seen)
    room.paste((8, 24, 48), mask=shade)
    room.paste(layer, mask=shape)


def save(scene: Image.Image, name: str, *widths: int, quality: int = 55) -> None:
    """Leaves out the sizes that would only enlarge the picture."""
    for width in widths:
        if width > scene.width * 1.2:
            continue
        file = OUT / (f"{name}-{width}.avif" if len(widths) > 1 else f"{name}.avif")
        file.parent.mkdir(exist_ok=True)
        size = (width, round(scene.height * width / scene.width))
        scene.resize(size, Image.LANCZOS).save(file, quality=quality, speed=4, max_threads=2)
        print(file.relative_to(OUT), size, f"{file.stat().st_size // 1000} kB")


if __name__ == "__main__":
    save(on_paper(picture("hero")), "hero", *WIDTHS)
    save(on_paper(picture("problem"), top=18), "problem", *WIDTHS)
    marking = on_paper(picture("marker-plate"))
    lay(marking, "bundle", (1268, 560, 190, 146), above=[(1222, 682), (1440, 692), (1521, 648)])
    save(marking, "misses", *WIDTHS)
    for number, sheet in enumerate(("fly-3", "fly-6", "fly-8"), start=1):  # Its last pages, on the wind.
        save(Image.open(SHEETS / f"{sheet}.png"), f"loose-{number}", 300)
    cards = picture("how-it-works")
    for number, (left, right) in enumerate(((27, 524), (584, 1059), (1122, 1600), (1661, 2146)), start=1):
        box = [round(edge * cards.width / 2172) for edge in (left, 109, right + 1, 622)]
        save(cards.crop(box), f"card-{number}", 480, 960)
    for screen in sorted((HERE / "shots").glob("screen-*.png")):
        save(Image.open(screen).convert("RGB").crop((0, 0, 1920, 1032)), screen.stem, 960, 1920, quality=60)
    for screen in sorted((HERE / "shots").glob("phone-screen-*.png")):
        save(Image.open(screen).convert("RGB"), f"{screen.stem}-720", 720, quality=60)
    save(Image.open(HERE / "shots/courtyard.png").convert("RGB"), "courtyard-1920", 1920)
