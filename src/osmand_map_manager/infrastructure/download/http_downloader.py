"""Téléchargeur HTTPS : redirections miroir, reprise Range, contrôle des tailles."""

from __future__ import annotations

import ssl
import zipfile
from collections.abc import Callable
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from osmand_map_manager.domain.maps import RemoteMap
from osmand_map_manager.domain.naming import local_obf_filename

DEFAULT_DOWNLOAD_URL = "https://download.osmand.net/download"
USER_AGENT = (
    "OsmAnd-Map-Manager/0.1 "
    "(personal map updater; +https://github.com/matdesbois/OsmAnd-Map-Manager)"
)
_CHUNK_SIZE = 64 * 1024


class DownloadError(Exception):
    """Échec de téléchargement, de contrôle de taille ou d'extraction."""


class HttpMapDownloader:
    """Adaptateur MapDownloader. HTTPS obligatoire hors tests locaux."""

    def __init__(
        self,
        download_url: str = DEFAULT_DOWNLOAD_URL,
        *,
        require_https: bool = True,
        timeout_s: float = 60.0,
    ) -> None:
        self._download_url = download_url
        self._require_https = require_https
        self._timeout_s = timeout_s
        if require_https:
            _ensure_https(download_url)

    def download(
        self,
        remote: RemoteMap,
        dest_dir: Path,
        progress: Callable[[int, int], None] | None = None,
    ) -> Path:
        dest_dir.mkdir(parents=True, exist_ok=True)
        zip_path = dest_dir / remote.catalog_name
        part_path = dest_dir / f"{remote.catalog_name}.part"
        self._download_zip(remote, part_path, progress)
        part_path.replace(zip_path)
        _verify_container_size(zip_path, remote.container_size)
        obf_path = dest_dir / local_obf_filename(remote.catalog_name)
        _extract_obf(zip_path, obf_path, remote.content_size)
        return obf_path

    def _download_zip(
        self,
        remote: RemoteMap,
        part_path: Path,
        progress: Callable[[int, int], None] | None,
    ) -> None:
        url = f"{self._download_url}?{urlencode({'file': remote.catalog_name})}"
        existing = part_path.stat().st_size if part_path.exists() else 0
        headers = {"User-Agent": USER_AGENT}
        if existing:
            headers["Range"] = f"bytes={existing}-"

        try:
            with self._open(url, headers) as response:
                status = getattr(response, "status", None) or response.getcode()
                final_url = response.geturl()
                if self._require_https:
                    _ensure_https(final_url)
                if existing and status == 200:
                    existing = 0
                    part_path.unlink(missing_ok=True)
                elif existing and status != 206:
                    raise DownloadError(
                        f"Reprise Range refusée pour {remote.catalog_name} "
                        f"(HTTP {status})."
                    )
                total = remote.container_size or _content_length(response, existing)
                received = existing
                if progress is not None and total:
                    progress(received, total)
                mode = "ab" if existing and status == 206 else "wb"
                with part_path.open(mode) as handle:
                    while True:
                        chunk = response.read(_CHUNK_SIZE)
                        if not chunk:
                            break
                        handle.write(chunk)
                        received += len(chunk)
                        if progress is not None and total:
                            progress(received, total)
        except HTTPError as exc:
            raise DownloadError(
                f"Téléchargement impossible pour {remote.catalog_name} "
                f"(HTTP {exc.code})."
            ) from exc
        except URLError as exc:
            raise DownloadError(
                f"Téléchargement impossible pour {remote.catalog_name} : {exc.reason}."
            ) from exc

    def _open(self, url: str, headers: dict[str, str]):
        request = Request(url, headers=headers, method="GET")
        context = ssl.create_default_context() if urlparse(url).scheme == "https" else None
        return urlopen(request, timeout=self._timeout_s, context=context)


def _content_length(response: object, existing: int) -> int | None:
    headers = getattr(response, "headers", None)
    if headers is None:
        return None
    raw = headers.get("Content-Length")
    if raw is None:
        return None
    try:
        length = int(raw)
    except ValueError:
        return None
    return existing + length if existing else length


def _ensure_https(url: str) -> None:
    if urlparse(url).scheme != "https":
        raise DownloadError(f"HTTPS obligatoire, URL refusée : {url}")


def _verify_container_size(zip_path: Path, container_size: int | None) -> None:
    actual = zip_path.stat().st_size
    if container_size is not None and actual != container_size:
        raise DownloadError(
            f"Taille zip {actual} différente de containerSize {container_size} "
            f"pour {zip_path.name}."
        )
    with zip_path.open("rb") as handle:
        signature = handle.read(2)
    if signature != b"PK":
        raise DownloadError(f"Fichier zip invalide : {zip_path.name}.")


def _extract_obf(zip_path: Path, obf_path: Path, content_size: int) -> None:
    try:
        with zipfile.ZipFile(zip_path) as archive:
            member = _obf_member_name(archive)
            with archive.open(member) as source, obf_path.open("wb") as target:
                while True:
                    chunk = source.read(_CHUNK_SIZE)
                    if not chunk:
                        break
                    target.write(chunk)
    except zipfile.BadZipFile as exc:
        raise DownloadError(f"Zip corrompu : {zip_path.name}.") from exc

    actual = obf_path.stat().st_size
    if actual != content_size:
        obf_path.unlink(missing_ok=True)
        raise DownloadError(
            f"Taille extraite {actual} différente de contentSize {content_size} "
            f"pour {obf_path.name}."
        )


def _obf_member_name(archive: zipfile.ZipFile) -> str:
    members = [
        info.filename
        for info in archive.infolist()
        if not info.is_dir() and Path(info.filename).name.lower().endswith(".obf")
    ]
    if len(members) != 1:
        raise DownloadError(
            "Le zip doit contenir exactement un fichier .obf, "
            f"trouvé : {members or 'aucun'}."
        )
    member = members[0]
    member_path = Path(member)
    if member_path.is_absolute() or ".." in member_path.parts:
        raise DownloadError(f"Chemin zip inattendu : {member}.")
    return member
