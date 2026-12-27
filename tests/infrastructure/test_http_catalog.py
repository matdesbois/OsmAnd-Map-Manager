from __future__ import annotations

import gzip
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from osmand_map_manager.infrastructure.catalog.http_catalog import (
    CatalogError,
    HttpRemoteCatalog,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "get_indexes_reduced.xml"


class _IndexesHandler(BaseHTTPRequestHandler):
    payload = FIXTURE.read_bytes()
    gzip_payload = False

    def log_message(self, format: str, *args: object) -> None:
        return

    def do_GET(self) -> None:  # noqa: N802
        body = gzip.compress(self.payload) if self.gzip_payload else self.payload
        self.send_response(200)
        self.send_header("Content-Type", "application/xml")
        if self.gzip_payload:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def indexes_server() -> str:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _IndexesHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    try:
        yield f"http://{host}:{port}/get_indexes"
    finally:
        server.shutdown()
        thread.join(timeout=2)


def test_http_catalog_reads_local_indexes(indexes_server: str, tmp_path: Path) -> None:
    catalog = HttpRemoteCatalog(
        indexes_server,
        cache_path=tmp_path / "indexes.xml",
        require_https=False,
    )
    keys = {item.key for item in catalog.list_standard_maps()}
    assert "Andorra_europe" in keys
    assert (tmp_path / "indexes.xml").is_file()


def test_http_catalog_reads_gzip(indexes_server: str) -> None:
    _IndexesHandler.gzip_payload = True
    try:
        catalog = HttpRemoteCatalog(indexes_server, require_https=False)
        assert len(catalog.list_standard_maps()) == 4
    finally:
        _IndexesHandler.gzip_payload = False


def test_http_catalog_requires_https() -> None:
    with pytest.raises(CatalogError, match="HTTPS"):
        HttpRemoteCatalog("http://download.osmand.net/get_indexes")
