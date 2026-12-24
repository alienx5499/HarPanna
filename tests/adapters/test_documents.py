import sys
from collections.abc import Iterator
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import pytest

from pagereader.adapters import documents
from pagereader.adapters.documents import download
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Document

CONTENT = b"%PDF a book"


class Site(HTTPServer):
    failures = 0
    requests = 0


class Page(BaseHTTPRequestHandler):
    server: Site

    def do_GET(self) -> None:
        self.server.requests += 1
        self.send_response(503 if self.server.requests <= self.server.failures else 200)
        self.end_headers()
        self.wfile.write(CONTENT)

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
    with pytest.raises(CannotContinue, match="not the recorded one"):
        download(book(site, b"%PDF another book"), tmp_path, pause=0)
    assert not list(tmp_path.iterdir())


def test_a_list_keeps_its_ending(site: Site, tmp_path: Path) -> None:
    listed = Document("streams", f"http://127.0.0.1:{site.server_port}/streams.txt", book(site).sha256)
    download(listed, tmp_path, pause=0)
    assert [file.name for file in tmp_path.iterdir()] == ["streams.txt"]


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
