from collections.abc import Iterator
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import pytest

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
