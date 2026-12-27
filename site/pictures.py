"""Cuts the page pictures for the web page out of CBSE's PDFs. Run with ../.venv/bin/python pictures.py

Boxes are pixels of a page drawn 1800 wide. I looked at every page here at that size. Covered are the
examiner's
marks: the rest of them around the publisher's white patches, and those that show through from the back.
"""

import json
from pathlib import Path

import pypdfium2
from PIL import Image, ImageDraw
from scenes import save

PDFS = Path(__file__).parent / "../local/documents"
HINDI = "2026-10-002-hindi-core"
OUTLINE = "#a9b8c6"
SHAPE = 1600 / 1234

# Place in the file: where the sheet starts, how wide it is, and what is covered.
BOOK = {
    1: (75, 0, 1650, []),
    2: (
        245,
        10,
        1500,
        [
            (345, 372, 442, 482),
            (440, 232, 915, 365),
            (1262, 232, 1745, 365),
            (342, 764, 558, 847),
            (239, 518, 350, 592),
            (424, 522, 536, 568),
            (505, 462, 566, 514),
            (1280, 510, 1440, 572),
            (710, 788, 812, 840),
            (1080, 668, 1296, 738),
            (1446, 664, 1534, 718),
        ],
    ),
    3: (125, 0, 1600, [(880, -9, 1000, 124), (1575, 408, 1700, 520), (1545, 128, 1650, 176)]),
    4: (
        235,
        20,
        1500,
        [
            (1020, 104, 1242, 250),
            (350, 170, 466, 310),
            (1648, 250, 1730, 385),
            (1478, 418, 1552, 516),
            (1358, 528, 1446, 612),
        ],
    ),
    5: (
        90,
        0,
        1600,
        [
            (860, -9, 1000, 56),
            (140, 262, 238, 366),
            (138, 858, 228, 970),
            (1532, 334, 1672, 416),
            (1532, 434, 1662, 530),
            (1544, 534, 1676, 662),
            (1588, 718, 1668, 832),
            (1378, 924, 1516, 1172),
        ],
    ),
    6: (205, 25, 1500, [(984, 84, 1134, 206), (322, 534, 416, 656), (1402, 288, 1512, 492)]),
    7: (
        118,
        0,
        1580,
        [
            (848, -9, 1054, 66),
            (140, 134, 242, 266),
            (924, 218, 1046, 396),
            (1198, 418, 1338, 542),
            (1228, 548, 1318, 662),
        ],
    ),
    8: (
        240,
        20,
        1505,
        [
            (1020, 82, 1146, 182),
            (328, 178, 656, 432),
            (1238, 418, 1328, 522),
            (1334, 538, 1418, 632),
            (1298, 628, 1402, 722),
            (1526, 798, 1632, 858),
            (1286, 892, 1404, 998),
        ],
    ),
    9: (
        130,
        0,
        1600,
        [(878, -9, 1104, 62), (190, 90, 268, 192), (1582, 324, 1698, 416), (1562, 918, 1698, 1032)],
    ),
    10: (190, 20, 1525, [(888, 94, 1110, 212), (338, 1070, 388, 1112)]),
    11: (
        150,
        0,
        1580,
        [
            (872, -9, 1012, 116),
            (180, 88, 284, 222),
            (1572, 194, 1682, 292),
            (1602, 298, 1708, 392),
            (1632, 398, 1760, 506),
            (1612, 564, 1722, 662),
            (1612, 684, 1706, 782),
            (1518, 132, 1566, 200),
        ],
    ),
    12: (205, 15, 1495, [(1010, 58, 1128, 172), (354, 200, 432, 312), (236, 498, 288, 562)]),
    13: (
        116,
        2,
        1600,
        [(785, -9, 1048, 80), (1512, 138, 1604, 252), (1580, 340, 1728, 420), (160, 596, 212, 664)],
    ),
    # The second scan lies 6 pixels left of the first and 1 above it, so the edges are moved by that much.
    14: (
        110,
        1,
        1600,
        [(780, -9, 1040, 64), (1506, 136, 1598, 250), (1588, 340, 1719, 420), (153, 595, 206, 662)],
    ),
    15: (285, 40, 1467, [(970, 68, 1232, 162), (404, 226, 502, 342), (362, 440, 414, 484)]),
    16: (134, 0, 1560, [(900, -9, 1034, 60), (1518, 270, 1574, 358), (1594, 674, 1694, 810)]),
    17: (245, 25, 1485, [(980, 62, 1200, 150), (394, 346, 478, 454)]),
    18: (140, 0, 1560, [(852, -9, 992, 64), (1634, 228, 1698, 336)]),
    19: (300, 62, 1470, [(1052, 96, 1180, 194), (330, 358, 420, 474)]),
    20: (
        130,
        0,
        1555,
        [(862, -9, 994, 112), (1526, 286, 1614, 408), (238, 980, 862, 1098), (224, 506, 338, 554)],
    ),
    21: (270, 30, 1470, [(1024, 104, 1126, 206), (368, 408, 482, 532), (1132, 1058, 1760, 1192)]),
    22: (128, 0, 1520, [(772, -9, 992, 96), (112, 230, 224, 356)]),
    23: (250, 25, 1445, [(960, 86, 1190, 170), (560, 880, 1660, 1160)]),
    24: (125, 0, 1560, []),
    25: (290, 20, 1450, []),
    # From here on the scans lie on their side in the file.
    26: (60, 118, 1720, []),
    27: (30, 125, 1654, []),
    28: (135, 85, 1658, []),
    29: (50, 82, 1643, []),
    30: (160, 95, 1635, []),
    31: (50, 90, 1650, []),
    32: (140, 104, 1658, []),
    33: (20, 15, 1766, []),
}


def drawn(document: str, place: int) -> Image.Image:
    page = pypdfium2.PdfDocument(PDFS / f"{document}.pdf")[place - 1]
    return page.render(scale=1800 / page.get_width()).to_pil().convert("RGB")


def cover(picture: Image.Image, box: tuple[int, int, int, int]) -> None:
    """A piece of paper over the box, as light as the paper around it, with a thin outline."""
    left, top, right, bottom = box
    edges = [
        picture.crop(edge)
        for edge in ((left, bottom, right, bottom + 6), (left - 6, max(0, top), left, bottom))
    ]
    around = sorted(pixel for edge in edges for pixel in edge.convert("L").get_flattened_data())
    light = max(around[len(around) * 2 // 3], 204)
    ImageDraw.Draw(picture).rounded_rectangle(
        box, 10, fill=(light - 3, light, light + 6), outline=OUTLINE, width=2
    )


def codes(page: int, picture: Image.Image) -> list[tuple[int, int, int, int]]:
    """The small square code of the page, from codes.json."""
    found = json.loads((Path(__file__).parent / "codes.json").read_text(encoding="utf-8"))[HINDI].get(
        str(page), []
    )
    sides = (picture.width, picture.height, picture.width, picture.height)
    return [tuple(round(share * side) for share, side in zip(box, sides, strict=True)) for box in found]


def sheet(place: int) -> Image.Image:
    left, top, width, covers = BOOK[place]
    picture = drawn(HINDI, place)
    for box in [*covers, *codes(place, picture)]:
        cover(picture, box)
    height = round(width * SHAPE if picture.height > picture.width else width / SHAPE)
    return picture.crop((left, top, left + width, top + height))


for place in BOOK:
    picture = sheet(place)
    save(picture, f"book/{place:02}", 480 if picture.width > picture.height else 370, quality=42)
    if place in (13, 14):
        save(picture, f"place-{place}", 1600, 800)

# What Patram sees when it reads a page number: the top 0.26 of the page.
strip = drawn(HINDI, 14)
for box in [*BOOK[14][3][:2], *codes(14, strip)]:
    cover(strip, box)
save(strip.crop((110, 0, 1719, 331)), "strip-14", 1609)
