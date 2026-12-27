from __future__ import annotations

import io
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from osmand_map_manager.domain.maps import RemoteMap
from osmand_map_manager.infrastructure.download.http_downloader import (
    DownloadError,
    HttpMapDownloader,
)

MAP_BYTES = b"fake-obf-content-for-andorra"
CATALOG_NAME = "Andorra_europe_2.obf.zip"


def _zip_bytes(payload: bytes = MAP_BYTES, member: str = "Andorra_europe_2.obf") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(member, payload)
    return buffer.getvalue()


class _MirrorHandler(BaseHTTPRequestHandler):
    zip_payload = _zip_bytes()
    missing_file = "Missing_europe_2.obf.zip"

    def log_message(self, format: str, *args: object) -> None:
        return

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/download":
            query = parse_qs(parsed.query)
            filename = (query.get("file") or [""])[0]
            if filename == self.missing_file:
                self.send_error(404, "missing")
                return
            self.send_response(302)
            self.send_header("Location", f"/mirror/{filename}")
            self.end_headers()
            return
        if parsed.path.startswith("/mirror/"):
            self._send_zip(self.zip_payload)
            return
        self.send_error(404, "unknown")

    def _send_zip(self, payload: bytes) -> None:
        range_header = self.headers.get("Range")
        if range_header and range_header.startswith("bytes="):
            start_text = range_header.removeprefix("bytes=").split("-", 1)[0]
            start = int(start_text or "0")
            chunk = payload[start:]
            self.send_response(206)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {start}-{len(payload) - 1}/{len(payload)}")
            self.send_header("Content-Length", str(len(chunk)))
            self.end_headers()
            self.wfile.write(chunk)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


@pytest.fixture
def mirror_server() -> str:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _MirrorHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    try:
        yield f"http://{host}:{port}/download"
    finally:
        server.shutdown()
        thread.join(timeout=2)


def _remote(zip_payload: bytes, content_size: int = len(MAP_BYTES)) -> RemoteMap:
    return RemoteMap(
        catalog_name=CATALOG_NAME,
        key="Andorra_europe",
        content_size=content_size,
        container_size=len(zip_payload),
    )


def test_download_follows_redirect_extracts_obf_without_version_suffix(
    mirror_server: str, tmp_path: Path
) -> None:
    zip_payload = _MirrorHandler.zip_payload
    downloader = HttpMapDownloader(mirror_server, require_https=False)
    seen: list[tuple[int, int]] = []
    obf_path = downloader.download(
        _remote(zip_payload),
        tmp_path,
        progress=lambda received, total: seen.append((received, total)),
    )
    assert obf_path.name == "Andorra_europe.obf"
    assert obf_path.read_bytes() == MAP_BYTES
    assert (tmp_path / CATALOG_NAME).stat().st_size == len(zip_payload)
    assert seen
    assert seen[-1] == (len(zip_payload), len(zip_payload))


def test_download_resumes_partial_file_with_range(
    mirror_server: str, tmp_path: Path
) -> None:
    zip_payload = _MirrorHandler.zip_payload
    part_path = tmp_path / f"{CATALOG_NAME}.part"
    part_path.write_bytes(zip_payload[:10])
    downloader = HttpMapDownloader(mirror_server, require_https=False)
    obf_path = downloader.download(_remote(zip_payload), tmp_path)
    assert obf_path.read_bytes() == MAP_BYTES
    assert not part_path.exists()


def test_download_rejects_wrong_content_size(mirror_server: str, tmp_path: Path) -> None:
    zip_payload = _MirrorHandler.zip_payload
    downloader = HttpMapDownloader(mirror_server, require_https=False)
    with pytest.raises(DownloadError, match="contentSize"):
        downloader.download(_remote(zip_payload, content_size=1), tmp_path)


def test_download_missing_file_raises(mirror_server: str, tmp_path: Path) -> None:
    downloader = HttpMapDownloader(mirror_server, require_https=False)
    remote = RemoteMap(
        catalog_name=_MirrorHandler.missing_file,
        key="Missing_europe",
        content_size=1,
        container_size=1,
    )
    with pytest.raises(DownloadError, match="HTTP 404"):
        downloader.download(remote, tmp_path)


def test_https_required_by_default() -> None:
    with pytest.raises(DownloadError, match="HTTPS"):
        HttpMapDownloader("http://download.osmand.net/download")
