"""Adaptateur MTP en lecture seule via gio / gvfs.

Le remplacement d'un gros ``.obf`` n'est pas encore testé : ``write_file``
refuse toute écriture sur le téléphone.
"""

from __future__ import annotations

from collections.abc import Sequence
from urllib.parse import quote

from osmand_map_manager.application.ports import StoredFile
from osmand_map_manager.infrastructure.phone.gio import GioClient, GioError

OSMAND_PACKAGE = "net.osmand"
OSMAND_RELATIVE_DIR = f"Android/data/{OSMAND_PACKAGE}/files"
INTERNAL_STORAGE_MARKERS = (
    "espace de stockage interne partagé",
    "internal shared storage",
    "internal storage",
)


class PhoneStorageError(Exception):
    """Téléphone MTP illisible ou dossier OsmAnd introuvable."""


class MtpPhoneStorage:
    def __init__(self, gio: GioClient, files_uri: str | None = None) -> None:
        self._gio = gio
        self._files_uri = files_uri

    @classmethod
    def connect(cls, gio: GioClient) -> "MtpPhoneStorage":
        storage = cls(gio)
        storage._files_uri = storage._resolve_osmand_dir()
        return storage

    def list_files(self) -> Sequence[StoredFile]:
        uri = self._require_uri()
        names = [line.strip() for line in self._gio.run(["list", uri]).splitlines()]
        files: list[StoredFile] = []
        for name in names:
            if not name or name.endswith("/"):
                continue
            files.append(StoredFile(name=name, size_bytes=self.file_size(name)))
        return tuple(files)

    def file_size(self, name: str) -> int:
        info = self._gio.run(["info", "-a", "standard::size", self._child_uri(name)])
        for line in info.splitlines():
            stripped = line.strip()
            if stripped.startswith("standard::size:"):
                return int(stripped.split("standard::size:", 1)[1].strip())
        raise PhoneStorageError(f"Taille MTP introuvable pour {name}.")

    def write_file(self, name: str, data: bytes) -> None:
        raise PhoneStorageError(
            "L'écriture MTP n'est pas encore activée : le remplacement d'un "
            f"gros .obf n'a pas été testé ({name}, {len(data)} octets)."
        )

    def _require_uri(self) -> str:
        if not self._files_uri:
            self._files_uri = self._resolve_osmand_dir()
        return self._files_uri

    def _child_uri(self, name: str) -> str:
        return f"{self._require_uri().rstrip('/')}/{quote(name)}"

    def _resolve_osmand_dir(self) -> str:
        volume = self._find_fairphone_volume()
        storage = self._find_internal_storage(volume)
        osmand_uri = _join_uri(storage, OSMAND_RELATIVE_DIR)
        try:
            self._gio.run(["list", osmand_uri])
        except GioError as exc:
            raise PhoneStorageError(
                "Dossier OsmAnd introuvable en MTP : "
                f"{OSMAND_RELATIVE_DIR}. Vérifiez que le téléphone est "
                "déverrouillé, en transfert de fichiers, et que net.osmand est installé."
            ) from exc
        return osmand_uri

    def _find_fairphone_volume(self) -> str:
        try:
            listing = self._gio.run(["mount", "-l"])
        except GioError as exc:
            raise PhoneStorageError(
                "Impossible de lister les volumes MTP. Installez gvfs-backends, "
                "déverrouillez le Fairphone et choisissez Transfert de fichiers."
            ) from exc
        for line in listing.splitlines():
            if "mtp://" not in line.lower():
                continue
            if "fairphone" not in line.lower():
                continue
            uri = _extract_mtp_uri(line)
            if uri:
                return uri
        raise PhoneStorageError(
            "Aucun volume MTP Fairphone visible. Déverrouillez le téléphone "
            "et choisissez Transfert de fichiers."
        )

    def _find_internal_storage(self, volume_uri: str) -> str:
        try:
            names = [
                line.strip().rstrip("/")
                for line in self._gio.run(["list", volume_uri]).splitlines()
                if line.strip()
            ]
        except GioError as exc:
            raise PhoneStorageError(
                "Volume MTP Fairphone illisible. Déverrouillez le téléphone."
            ) from exc
        for name in names:
            if name.lower() in INTERNAL_STORAGE_MARKERS:
                return _join_uri(volume_uri, name)
        if len(names) == 1:
            return _join_uri(volume_uri, names[0])
        raise PhoneStorageError(
            "Stockage interne MTP introuvable sur le Fairphone 6."
        )


def _join_uri(base: str, relative: str) -> str:
    parts = [quote(part) for part in relative.split("/") if part]
    return base.rstrip("/") + "/" + "/".join(parts)


def _extract_mtp_uri(line: str) -> str | None:
    start = line.lower().find("mtp://")
    if start < 0:
        return None
    uri = line[start:].strip()
    return uri.split()[0]
