"""How src/pagereader/adapters/hand_traits.npy was learned. Run it from the project folder to get it again:

uv run python data/handwriting/learn.py

Every book has one writer. A trait is a mix of stroke shapes and widths that differs much between the books
and little between the pages of one book, so nobody has to say who wrote what. Every page is also learned from
a copy that looks scanned again, or the traits would tell the scanners apart and not only the writers.
A page with a known fault in the published PDF may not be of its book, so it does not teach.
"""

from concurrent.futures import ProcessPoolExecutor
from functools import partial
from io import BytesIO
from pathlib import Path
from random import Random
from statistics import median

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

from pagereader.adapters.case_files import load_documents
from pagereader.adapters.documents import download
from pagereader.adapters.handwriting import LEARNED, Shares, turns, written_ink
from pagereader.adapters.pictures import open_pdf, whole_page
from pagereader.adapters.scan_files import load_books
from pagereader.application.preparation import attempt_all
from pagereader.domain.handwriting import FEWEST, LITTLE_INK, TRAITS

SETS = (
    *("books-2017", "hindi-2017", "books-2018", "books-2019", "hindi-2019"),
    *("books-2024", "hindi-2024", "books-2025", "hindi-2025", "books-2026", "hindi-2026"),
)
"""The books of 2022 and 2023 are kept for a test on books that taught nothing."""
DOCUMENTS = Path("local/documents")
ODD = 2.2
"""A page this many times as far from its book as is usual is a title page, a map or a stranger's page."""
CALM = 0.3
"""Keeps a stroke shape that hardly varies in these books from counting too much in others."""


def main() -> None:
    sets = [Path("data") / name for name in SETS]
    documents = [each for folder in sets for each in load_documents(folder)]
    faulty = {
        book.document.removesuffix(".pdf"): {fault.place for fault in book.real_faults}
        for folder in sets
        for book in load_books(folder)
    }
    attempt_all(documents, partial(download, folder=DOCUMENTS))
    names = [each.name for each in documents]
    with ProcessPoolExecutor() as pool:
        read = pool.map(_pages, names, [faulty[name] for name in names])
        books = [book for book in read if len(book) >= FEWEST]
    np.save(LEARNED, learn(books).astype(np.float32))
    print(f"{sum(map(len, books))} pages and copies of {len(books)} books")


def learn(books: list[Shares]) -> Shares:
    """First row: the usual share of each pair and width. Then one row of weights for each trait."""
    centres = np.array([book.mean(axis=0) for book in books])
    apart = np.concatenate([book - centre for book, centre in zip(books, centres, strict=True)])
    within = apart.T @ apart / len(apart)
    within += CALM * np.trace(within) / len(within) * np.eye(len(within))
    even = np.linalg.inv(np.linalg.cholesky(within))
    _, mixes = np.linalg.eigh(even @ np.cov(centres.T) @ even.T)
    return np.vstack([centres.mean(axis=0), mixes[:, ::-1][:, :TRAITS].T @ even])


def scanned_again(page: Image.Image, random: Random) -> Image.Image:
    moved = page.rotate(
        random.uniform(-3, 3),
        Image.Resampling.BICUBIC,
        translate=(random.randint(-8, 8), random.randint(-8, 8)),
        fillcolor=(235, 235, 235),
    )
    lit = ImageEnhance.Brightness(moved).enhance(random.uniform(0.9, 1.08))
    lit = ImageEnhance.Contrast(lit).enhance(random.uniform(0.85, 1.15))
    file = BytesIO()
    soft = lit.filter(ImageFilter.GaussianBlur(random.uniform(0, 1.2)))
    soft.save(file, "JPEG", quality=random.randint(50, 90))
    return Image.open(file).convert("RGB")


def _pages(name: str, faulty: set[int]) -> Shares:
    """The written pages of a book, then their copies. `faulty` are the places that do not teach."""
    with open_pdf(DOCUMENTS / f"{name}.pdf") as document:
        drawn = [whole_page(page) for page in document]
    measured = [None if place in faulty else _shares(page) for place, page in enumerate(drawn, start=1)]
    copies = [_shares(scanned_again(page, Random(f"{name} {place}"))) for place, page in enumerate(drawn)]
    kept = [place for place, shares in enumerate(measured) if shares is not None]
    if len(kept) < FEWEST:
        return np.empty((0, 0))
    pages = np.array([measured[place] for place in kept])
    far = np.linalg.norm(pages - pages.mean(axis=0), axis=1)
    usual = far < ODD * median(far)
    again = [copies[place] for place, own in zip(kept, usual, strict=True) if own]
    return np.array([*pages[usual], *(shares for shares in again if shares is not None)])


def _shares(page: Image.Image) -> Shares | None:
    shares, edge = turns(written_ink(page.convert("L"))[0])
    return shares if edge >= LITTLE_INK else None


if __name__ == "__main__":
    main()
