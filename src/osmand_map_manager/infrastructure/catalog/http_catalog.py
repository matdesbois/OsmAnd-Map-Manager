"""Catalogue HTTPS ``get_indexes``, avec cache local."""

from __future__ import annotations

import gzip
import ssl
from collections.abc import Sequence
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from osmand_map_manager.domain.maps import RemoteMap
from osmand_map_manager.infrastructure.catalog.indexes_parser import parse_get_indexes
from osmand_map_manager.infrastructure.download.http_downloader import USER_AGENT

DEFAULT_INDEXES_URL = "https://download.osmand.net/get_indexes"


class CatalogError(Exception):
    """Index OsmAnd injoignable ou XML inattendu."""


class HttpRemoteCatalog:
    def __init__(
        self,
        indexes_url: str = DEFAULT_INDEXES_URL,
        *,
        cache_path: Path | None = None,
        require_https: bool = True,
        timeout_s: float = 60.0,
    ) -> None:
        self._indexes_url = indexes_url
        self._cache_path = cache_path
        self._require_https = require_https
        self._timeout_s = timeout_s
        self._maps: tuple[RemoteMap, ...] | None = None
        if require_https and urlparse(indexes_url).scheme != "https":
            raise CatalogError(f"HTTPS obligatoire, URL refusée : {indexes_url}")

    def list_standard_maps(self) -> Sequence[RemoteMap]:
        if self._maps is None:
            self._maps = tuple(parse_get_indexes(self._load_xml()))
        return self._maps

    def refresh(self) -> Sequence[RemoteMap]:
        self._maps = None
        return self.list_standard_maps()

    def _load_xml(self) -> bytes:
        try:
            xml_bytes = self._download()
        except CatalogError:
            cached = self._read_cache()
            if cached is None:
                raise
            return cached
        self._write_cache(xml_bytes)
        return xml_bytes

    def _download(self) -> bytes:
        request = Request(
            self._indexes_url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept-Encoding": "gzip",
            },
            method="GET",
        )
        context = (
            ssl.create_default_context()
            if urlparse(self._indexes_url).scheme == "https"
            else None
        )
        try:
            with urlopen(request, timeout=self._timeout_s, context=context) as response:
                final_url = response.geturl()
                if self._require_https and urlparse(final_url).scheme != "https":
                    raise CatalogError(f"HTTPS obligatoire, URL refusée : {final_url}")
                payload = response.read()
                encoding = (response.headers.get("Content-Encoding") or "").lower()
        except HTTPError as exc:
            raise CatalogError(f"Index OsmAnd indisponible (HTTP {exc.code}).") from exc
        except URLError as exc:
            raise CatalogError(f"Index OsmAnd injoignable : {exc.reason}.") from exc
        if encoding == "gzip" or payload.startswith(b"\x1f\x8b"):
            try:
                payload = gzip.decompress(payload)
            except OSError as exc:
                raise CatalogError("Index OsmAnd gzip illisible.") from exc
        if b"<osmand_regions" not in payload[:500] and b"<osmand_regions" not in payload:
            raise CatalogError("Index OsmAnd XML inattendu.")
        return payload

    def _read_cache(self) -> bytes | None:
        if self._cache_path is None or not self._cache_path.is_file():
            return None
        return self._cache_path.read_bytes()

    def _write_cache(self, xml_bytes: bytes) -> None:
        if self._cache_path is None:
            return
        self._cache_path.parent.mkdir(parents=True, exist_ok=True)
        self._cache_path.write_bytes(xml_bytes)
