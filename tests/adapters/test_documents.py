import sys
from collections.abc import Iterator, Sequence
from dataclasses import replace
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from pathlib import Path
from threading import Barrier, Thread
from time import sleep
from zipfile import ZipFile

import pytest
from PIL import Image

from pagereader.adapters import documents
from pagereader.adapters.documents import AT_ONCE, download, download_all
from pagereader.adapters.pictures import open_pdf
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Document

CONTENT = b"%PDF a book"


class Site(HTTPServer):
    content = CONTENT
    failures = 0
    requests = 0


class Page(BaseHTTPRequestHandler):
    server: Site

    def do_GET(self) -> None:
        self.server.requests += 1
        self.send_response(503 if self.server.requests <= self.server.failures else 200)
        self.end_headers()
        self.wfile.write(self.server.content)

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def site() -> Iterator[Site]:
    with Site(("127.0.0.1", 0), Page) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        yield server
        server.shutdown()


def book(site: Site, content: bytes = CONTENT) -> Document:
    return Document("book", f"http://127.0.0.1:{site.server_port}/book.pdf", sha256(content).hexdigest())


def test_a_download_is_retried_and_then_not_repeated(site: Site, tmp_path: Path) -> None:
    site.failures = 2
    download(book(site), tmp_path, pause=0)
    download(book(site), tmp_path, pause=0)
    assert (tmp_path / "book.pdf").read_bytes() == CONTENT
    assert site.requests == 3


def test_a_site_that_stays_down_is_named(site: Site, tmp_path: Path) -> None:
    site.failures = 99
    with pytest.raises(CannotContinue, match=r"book.*503"):
        download(book(site), tmp_path, pause=0)


def test_a_changed_document_is_refused_and_not_kept(site: Site, tmp_path: Path) -> None:
    with pytest.raises(CannotContinue, match="it is not the recorded file"):
        download(book(site, b"%PDF another book"), tmp_path, pause=0)
    assert not list(tmp_path.iterdir())


def test_a_list_keeps_its_ending(site: Site, tmp_path: Path) -> None:
    listed = Document("streams", f"http://127.0.0.1:{site.server_port}/streams.txt", book(site).sha256)
    download(listed, tmp_path, pause=0)
    assert [file.name for file in tmp_path.iterdir()] == ["streams.txt"]


def zipped(*names: str) -> bytes:
    file = BytesIO()
    with ZipFile(file, "w") as packed:
        for name in names:
            packed.writestr(name, CONTENT)
    return file.getvalue()


def test_a_zip_file_stands_for_the_pdf_in_it(site: Site, tmp_path: Path) -> None:
    packed = replace(book(site), url=f"http://127.0.0.1:{site.server_port}/book.zip")
    site.content = zipped("Book 1.PDF", "read me.txt")
    download(packed, tmp_path, pause=0)
    assert (tmp_path / "book.pdf").read_bytes() == CONTENT
    site.content = zipped("one.pdf", "two.pdf")
    with pytest.raises(CannotContinue, match="2 PDFs, not one"):
        download(replace(packed, name="other"), tmp_path, pause=0)


def table(site: Site) -> Document:
    return Document("pages", f"http://127.0.0.1:{site.server_port}/pages.parquet", book(site).sha256)


def test_a_table_is_unpacked_before_it_counts_as_there(
    site: Site, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def stopped(content: bytes, folder: Path) -> None:
        assert content == CONTENT
        raise KeyboardInterrupt

    monkeypatch.setattr(documents, "parquet_reader", lambda: None)
    monkeypatch.setattr(documents, "unpack", stopped)
    with pytest.raises(KeyboardInterrupt):
        download(table(site), tmp_path, pause=0)
    assert not (tmp_path / "pages.parquet").exists()


def test_the_missing_package_is_named_before_the_download(
    site: Site, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(sys.modules, "pyarrow.parquet", None)
    with pytest.raises(CannotContinue, match="--with pyarrow"):
        download(table(site), tmp_path, pause=0)
    assert site.requests == 0


@pytest.fixture
def sideways(site: Site) -> Document:
    """Two tall pages. The black corner is at the top left once a page is upright."""
    pages = [Image.new("RGB", (100, 200), "white") for _ in range(2)]
    pages[0].paste("black", (90, 0, 100, 10))
    pages[1].paste("black", (0, 190, 10, 200))
    file = BytesIO()
    pages[0].save(file, "PDF", save_all=True, append_images=pages[1:])
    site.content = file.getvalue()
    return replace(book(site, site.content), turns=(270, 90))


def test_a_book_on_its_side_is_turned_and_downloaded_once(
    site: Site, tmp_path: Path, sideways: Document
) -> None:
    download(sideways, tmp_path, pause=0)
    download(sideways, tmp_path, pause=0)
    assert site.requests == 1
    assert (tmp_path / "book.as-published.pdf").read_bytes() == site.content
    with open_pdf(tmp_path / "book.pdf") as upright:
        for page in upright:
            image = page.render().to_pil().convert("L")
            assert image.width == 2 * image.height
            assert image.getpixel((2, 2)) < 60 < 200 < image.getpixel((image.width - 3, image.height - 3))


def test_a_turned_book_that_was_removed_comes_back(site: Site, tmp_path: Path, sideways: Document) -> None:
    download(sideways, tmp_path, pause=0)
    (tmp_path / "book.pdf").unlink()
    download(sideways, tmp_path, pause=0)
    assert (tmp_path / "book.pdf").exists()


def test_every_page_needs_its_turn(tmp_path: Path, sideways: Document) -> None:
    with pytest.raises(CannotContinue, match=r"2 pages, but 1 turns"):
        download(replace(sideways, turns=(90,)), tmp_path, pause=0)
    assert not list(tmp_path.iterdir())


LISTED = [Document(str(number), "", "") for number in range(5 * AT_ONCE)]


def test_several_are_fetched_at_once_and_failures_keep_their_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    together = Barrier(AT_ONCE, timeout=10)

    def refuse_odd(document: Document, folder: Path) -> None:
        together.wait()
        sleep((len(LISTED) - int(document.name)) / 1000)  # the first of the four is done last
        if int(document.name) % 2:
            raise CannotContinue(f"{document.name} is refused")

    monkeypatch.setattr(documents, "download", refuse_odd)
    with pytest.raises(CannotContinue) as refused:
        download_all(LISTED, tmp_path)
    odd = [f"{number} is refused" for number in range(1, len(LISTED), 2)]
    assert str(refused.value) == "\n- ".join([f"{len(odd)} of {len(LISTED)} failed:", *odd])


def test_nothing_new_is_started_after_a_stop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    started = []

    def stopped(document: Document, folder: Path) -> None:
        started.append(document)
        sleep(0.05)
        raise KeyboardInterrupt

    monkeypatch.setattr(documents, "download", stopped)
    with pytest.raises(KeyboardInterrupt):
        download_all(LISTED, tmp_path)
    assert len(started) < len(LISTED)


def test_only_one_book_is_turned_at_a_time(
    site: Site, tmp_path: Path, sideways: Document, monkeypatch: pytest.MonkeyPatch
) -> None:
    turning: list[Path] = []

    def turn(content: bytes, turns: Sequence[int], file: Path) -> None:
        turning.append(file)
        sleep(0.02)
        assert turning == [file]
        turning.clear()

    monkeypatch.setattr(documents, "save_turned", turn)
    download_all([replace(sideways, name=str(number)) for number in range(AT_ONCE)], tmp_path)
    assert len(list(tmp_path.glob("*.as-published.pdf"))) == AT_ONCE
