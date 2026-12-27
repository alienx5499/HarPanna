"""Makes the layers of the last scene. Run with ../.venv/bin/python closing.py

The film already cut the courtyard into layers (../../video/film/assets/art). This
takes the person out of the empty
courtyard, continues the ground downwards as a tile, and packs everything that moves into one picture.
All places are in pixels of the film, 1920 wide. SKY rows of it are left out at the top.
"""

import json

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scenes import OUT, PAPER, save
from scenes import SHEETS as ART

SKY = 180
GROUND = np.array((193, 219, 239))  # --ground in style.css.
# Size of the person's parts in the packed picture. They stand 0.3 of the film's size in the scene.
PEOPLE = 0.95


def numbers(picture: Image.Image) -> np.ndarray:
    return np.asarray(picture, dtype=np.float32)


def as_picture(pixels: np.ndarray) -> Image.Image:
    return Image.fromarray(pixels.clip(0, 255).astype(np.uint8))


def cover(plate: Image.Image, corners: list[tuple[int, int]], aside: int) -> Image.Image:
    """Lays clean ground from the same rows over a shape, in the tone of the ground around the shape."""
    shape = Image.new("L", plate.size, 0)
    ImageDraw.Draw(shape).polygon(corners, fill=255)
    around = numbers(shape.filter(ImageFilter.MaxFilter(25))) - numbers(shape) > 128
    pixels, clean = numbers(plate), np.roll(numbers(plate), aside, axis=1)
    clean += np.median(pixels[around], axis=0) - np.median(clean[numbers(shape) > 128], axis=0)
    soft = numbers(shape.filter(ImageFilter.GaussianBlur(5)))[..., None] / 255
    return as_picture(pixels * (1 - soft) + clean * soft)


def ground_tile(plate: Image.Image) -> Image.Image:
    """The grain of the ground at the lower edge, made to repeat without a seam."""
    strip = numbers(plate.crop((0, 1026, 1920, 1080)))
    strip -= numbers(as_picture(strip).filter(ImageFilter.GaussianBlur(9)))
    rows = np.concatenate([np.roll(strip[:: 1 if row % 2 else -1], 433 * row, axis=1) for row in range(6)])[
        :320
    ]
    tile, turn = rows[:, 40:1000].copy(), np.linspace(0, np.pi / 2, 40)[None, :, None]
    tile[:, -40:] = tile[:, -40:] * np.cos(turn) + rows[:, :40] * np.sin(
        turn
    )  # Runs into what stood before its first column.
    return as_picture(tile * 0.9 + GROUND)


def pack(parts: dict[str, Image.Image], width: int) -> tuple[Image.Image, dict[str, list[int]]]:
    """Lays the parts in rows and says where each one is."""
    places, x, y, tall = {}, 0, 0, 0
    for name, part in parts.items():
        if x + part.width > width:
            x, y, tall = 0, y + tall + 2, 0
        places[name] = [x, y, part.width, part.height]
        x, tall = x + part.width + 2, max(tall, part.height)
    sheet = Image.new("RGBA", (width, y + tall))
    for name, part in parts.items():
        sheet.paste(part, places[name][:2])
    return sheet, places


if __name__ == "__main__":
    plate = Image.open(ART / "day.jpg").convert("RGB")
    plate = cover(plate, [(1782, 682), (1920, 682), (1920, 950), (1782, 950)], 300)
    plate = cover(plate, [(1604, 952), (1700, 938), (1896, 918), (1896, 960), (1700, 990), (1640, 990)], 780)
    tone = np.array(PAPER) / np.median(numbers(plate.crop((0, 0, 900, 200))).reshape(-1, 3), axis=0)
    plate = as_picture(numbers(plate) * tone)
    save(plate.crop((0, SKY, 1920, 1080)), "yard", 960, 1920, quality=52)
    ground_tile(plate).save(OUT / "ground.avif", quality=40, speed=3)

    film = json.loads((ART / "art.json").read_text())
    parts, at = {}, {}
    for name in [f"day-{number}" for number in range(2, 10)] + ["day-shade", "day-peg-a", "day-peg-b"]:
        part = Image.open(ART / f"{name}.png").convert("RGBA")
        parts[name] = as_picture(np.dstack([numbers(part)[..., :3] * tone, numbers(part)[..., 3]]))
        x, y, wide, tall = film[name]
        at[name] = [round(x, 1), round(y - SKY, 1), round(wide, 1), round(tall, 1)]
    for name in ("clerk-look", "clerk-body", "clerk-arm", "clerk-carry", "shoe", "cloth", "peg-red-open"):
        part = Image.open(ART / f"{name}.png").convert("RGBA")
        size = 110 if name == "peg-red-open" else round(part.height * PEOPLE)
        parts[name] = part.resize((round(part.width * size / part.height), size), Image.LANCZOS)
        if name in film:
            at[name] = film[name]
    sheet, places = pack(parts, 1100)
    sheet.save(OUT / "layers.avif", quality=58, speed=3)
    layers = {name: {"from": places[name], "at": at.get(name)} for name in parts}
    (OUT / "layers.json").write_text(json.dumps(layers), encoding="utf-8")
    for file in ("ground.avif", "layers.avif"):
        print(file, Image.open(OUT / file).size, f"{(OUT / file).stat().st_size // 1000} kB")
