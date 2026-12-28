"""Adaptateur MTP via gio / gvfs : inventaire et remplacement de cartes."""

from __future__ import annotations

import os
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote

from osmand_map_manager.application.ports import StoredFile, UsbDevice
from osmand_map_manager.infrastructure.phone.gio import GioClient, GioError
from osmand_map_manager.infrastructure.usb.sysfs import SysfsDeviceWatcher

OSMAND_PACKAGE = "net.osmand"
OSMAND_RELATIVE_DIR = f"Android/data/{OSMAND_PACKAGE}/files"
INTERNAL_STORAGE_MARKERS = (
    "espace de stockage interne partagé",
    "internal shared storage",
    "internal storage",
)
LIST_ATTEMPTS = 5
LIST_RETRY_DELAY_S = 0.4


class PhoneStorageError(Exception):
    """Téléphone MTP illisible ou dossier OsmAnd introuvable."""


class MtpPhoneStorage:
    def __init__(self, gio: GioClient, files_uri: str | None = None) -> None:
        self._gio = gio
        self._files_uri = files_uri
        self._device: UsbDevice | None = None

    @classmethod
    def connect(
        cls,
        gio: GioClient,
        device: UsbDevice | None = None,
    ) -> "MtpPhoneStorage":
        storage = cls(gio)
        storage._device = device if device is not None else SysfsDeviceWatcher().find_fairphone()
        storage._files_uri = storage._resolve_osmand_dir()
        return storage

    def list_files(self) -> Sequence[StoredFile]:
        names = self._list_file_names(self._require_uri())
        files: list[StoredFile] = []
        for name in names:
            files.append(StoredFile(name=name, size_bytes=self.file_size(name)))
        return tuple(files)

    def file_size(self, name: str) -> int:
        try:
            info = self._gio.run(["info", "-a", "standard::size", self._child_uri(name)])
        except GioError:
            fuse_file = self._fuse_child(self._require_uri(), name)
            if fuse_file is not None and fuse_file.is_file():
                return fuse_file.stat().st_size
            raise PhoneStorageError(f"Taille MTP introuvable pour {name}.")
        for line in info.splitlines():
            stripped = line.strip()
            if stripped.startswith("standard::size:"):
                return int(stripped.split("standard::size:", 1)[1].strip())
        fuse_file = self._fuse_child(self._require_uri(), name)
        if fuse_file is not None and fuse_file.is_file():
            return fuse_file.stat().st_size
        raise PhoneStorageError(f"Taille MTP introuvable pour {name}.")

    def write_file(self, name: str, data: bytes) -> None:
        raise PhoneStorageError(
            "L'écriture MTP d'octets en mémoire est refusée. "
            f"Utilisez replace_from_path pour un fichier local ({name}, {len(data)} octets)."
        )

    def replace_from_path(self, name: str, source: Path) -> None:
        if not source.is_file():
            raise PhoneStorageError(f"Fichier local introuvable : {source}")
        expected = source.stat().st_size
        try:
            current = self.file_size(name)
        except (GioError, PhoneStorageError) as exc:
            raise PhoneStorageError(
                f"Carte absente du téléphone, remplacement refusé : {name}."
            ) from exc
        if current < 0:
            raise PhoneStorageError(f"Taille MTP invalide pour {name}.")

        part_name = f"{name}.part"
        part_uri = self._child_uri(part_name)
        dest_uri = self._child_uri(name)
        try:
            self._gio.run(["copy", str(source), part_uri])
            copied = self.file_size(part_name)
            if copied != expected:
                raise PhoneStorageError(
                    f"Copie MTP incomplète pour {name} : {copied} octets au lieu de {expected}."
                )
            self._gio.run(["remove", dest_uri])
            try:
                self._gio.run(["move", part_uri, dest_uri])
            except GioError:
                self._gio.run(["copy", str(source), dest_uri])
                self._remove_quietly(part_name)
            final_size = self.file_size(name)
            if final_size != expected:
                raise PhoneStorageError(
                    f"Taille après remplacement {final_size} différente de {expected} "
                    f"pour {name}."
                )
        except (GioError, PhoneStorageError):
            self._remove_quietly(part_name)
            raise

    def install_from_path(self, name: str, source: Path) -> None:
        if not source.is_file():
            raise PhoneStorageError(f"Fichier local introuvable : {source}")
        expected = source.stat().st_size
        try:
            self.file_size(name)
        except (GioError, PhoneStorageError):
            pass
        else:
            raise PhoneStorageError(
                f"Carte déjà présente, installation refusée : {name}."
            )

        part_name = f"{name}.part"
        part_uri = self._child_uri(part_name)
        dest_uri = self._child_uri(name)
        try:
            self._gio.run(["copy", str(source), part_uri])
            copied = self.file_size(part_name)
            if copied != expected:
                raise PhoneStorageError(
                    f"Copie MTP incomplète pour {name} : {copied} octets au lieu de {expected}."
                )
            try:
                self._gio.run(["move", part_uri, dest_uri])
            except GioError:
                self._gio.run(["copy", str(source), dest_uri])
                self._remove_quietly(part_name)
            final_size = self.file_size(name)
            if final_size != expected:
                raise PhoneStorageError(
                    f"Taille après installation {final_size} différente de {expected} "
                    f"pour {name}."
                )
        except (GioError, PhoneStorageError):
            self._remove_quietly(part_name)
            raise

    def _remove_quietly(self, name: str) -> None:
        try:
            self._gio.run(["remove", self._child_uri(name)])
        except GioError:
            return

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
            self._list_names(osmand_uri)
        except PhoneStorageError as exc:
            raise PhoneStorageError(
                "Dossier OsmAnd introuvable en MTP : "
                f"{OSMAND_RELATIVE_DIR}. Vérifiez que le téléphone est "
                "déverrouillé, en transfert de fichiers, et que net.osmand est installé. "
                f"{exc}"
            ) from exc
        return osmand_uri

    def _find_fairphone_volume(self) -> str:
        try:
            listing = self._gio.run(["mount", "-li"])
        except GioError as exc:
            raise PhoneStorageError(
                "Impossible de lister les volumes MTP. Installez gvfs-backends, "
                "déverrouillez le Fairphone et choisissez Transfert de fichiers."
            ) from exc
        volumes = _parse_mtp_volumes(listing)
        chosen = _select_fairphone_volume(volumes, self._device)
        if chosen is None:
            raise PhoneStorageError(
                "Aucun volume MTP Fairphone visible. Déverrouillez le téléphone "
                "et choisissez Transfert de fichiers."
            )
        self._mount_volume(chosen.uri)
        return chosen.uri

    def _mount_volume(self, uri: str) -> None:
        try:
            self._gio.run(["mount", uri])
        except GioError as exc:
            detail = str(exc).lower()
            if "already mounted" in detail or "déjà monté" in detail:
                return
            raise PhoneStorageError(
                "Impossible de monter le volume MTP du Fairphone. "
                f"{exc} Déverrouillez le téléphone et choisissez Transfert de fichiers."
            ) from exc

    def _find_internal_storage(self, volume_uri: str) -> str:
        try:
            names = self._list_names(volume_uri)
        except PhoneStorageError as exc:
            raise PhoneStorageError(
                "Volume MTP Fairphone illisible. Déverrouillez le téléphone. "
                f"{exc}"
            ) from exc
        for name in names:
            if name.lower() in INTERNAL_STORAGE_MARKERS:
                return _join_uri(volume_uri, name)
        if len(names) == 1:
            return _join_uri(volume_uri, names[0])
        visible = ", ".join(names) if names else "aucun dossier"
        raise PhoneStorageError(
            "Stockage interne MTP introuvable sur le Fairphone 6. "
            f"Vu : {visible}."
        )

    def _list_names(self, uri: str) -> list[str]:
        return self._list_entries(uri, files_only=False)

    def _list_file_names(self, uri: str) -> list[str]:
        return self._list_entries(uri, files_only=True)

    def _list_entries(self, uri: str, *, files_only: bool) -> list[str]:
        last_error: Exception | None = None
        for attempt in range(LIST_ATTEMPTS):
            try:
                names = []
                for line in self._gio.run(["list", uri]).splitlines():
                    stripped = line.strip()
                    if files_only and stripped.endswith("/"):
                        continue
                    name = _normalize_entry(stripped)
                    if name:
                        names.append(name)
                if names:
                    return names
            except GioError as exc:
                last_error = exc
            fuse_names = self._fuse_list_names(uri, files_only=files_only)
            if fuse_names:
                return fuse_names
            if attempt + 1 < LIST_ATTEMPTS:
                time.sleep(LIST_RETRY_DELAY_S)
        if last_error is not None:
            raise PhoneStorageError(str(last_error)) from last_error
        return []

    def _fuse_list_names(self, uri: str, *, files_only: bool) -> list[str]:
        directory = _gvfs_dir_for_uri(uri)
        if directory is None or not directory.is_dir():
            return []
        names = []
        for path in directory.iterdir():
            if path.name.startswith("."):
                continue
            if files_only and not path.is_file():
                continue
            names.append(path.name)
        return sorted(names)

    def _fuse_child(self, uri: str, name: str) -> Path | None:
        directory = _gvfs_dir_for_uri(uri)
        if directory is None:
            return None
        return directory / name


def _join_uri(base: str, relative: str) -> str:
    parts = [quote(part) for part in relative.split("/") if part]
    return base.rstrip("/") + "/" + "/".join(parts)


def _extract_mtp_uri(line: str) -> str | None:
    start = line.lower().find("mtp://")
    if start < 0:
        return None
    uri = line[start:].strip()
    return uri.split()[0]


@dataclass(frozen=True)
class _MtpVolume:
    name: str
    uri: str
    mounted: bool


def _parse_mtp_volumes(listing: str) -> tuple[_MtpVolume, ...]:
    volumes: list[_MtpVolume] = []
    name = ""
    uri: str | None = None
    mounted = False

    def flush() -> None:
        nonlocal name, uri, mounted
        if uri:
            volumes.append(_MtpVolume(name=name, uri=uri, mounted=mounted))
        name = ""
        uri = None
        mounted = False

    for raw in listing.splitlines():
        stripped = raw.strip()
        lower = stripped.lower()
        if lower.startswith("drive(") or lower.startswith("volume("):
            flush()
            name = stripped.split(":", 1)[-1].strip()
            continue
        extracted = _extract_mtp_uri(stripped)
        if extracted is None:
            continue
        uri = extracted
        if lower.startswith("mount(") or " -> " in stripped:
            mounted = True
    flush()
    unique: dict[str, _MtpVolume] = {}
    for volume in volumes:
        previous = unique.get(volume.uri)
        if previous is None or (volume.mounted and not previous.mounted):
            unique[volume.uri] = volume
        elif previous is not None and volume.name and not previous.name:
            unique[volume.uri] = _MtpVolume(
                name=volume.name,
                uri=volume.uri,
                mounted=previous.mounted or volume.mounted,
            )
    return tuple(unique.values())


def _select_fairphone_volume(
    volumes: Sequence[_MtpVolume],
    device: UsbDevice | None,
) -> _MtpVolume | None:
    named = [volume for volume in volumes if _looks_like_fairphone(volume)]
    if len(named) == 1:
        return named[0]
    if named:
        mounted = [volume for volume in named if volume.mounted]
        return mounted[0] if mounted else named[0]
    if device is not None and device.busnum is not None and device.devnum is not None:
        matched = [
            volume
            for volume in volumes
            if _usb_uri_matches(volume.uri, device.busnum, device.devnum)
        ]
        if len(matched) == 1:
            return matched[0]
    if device is not None and len(volumes) == 1:
        return volumes[0]
    return None


def _looks_like_fairphone(volume: _MtpVolume) -> bool:
    blob = f"{volume.name} {volume.uri}".lower()
    return "fairphone" in blob or "gen. 6" in blob


def _normalize_entry(line: str) -> str:
    text = line.strip().rstrip("/")
    if not text:
        return ""
    if "://" in text:
        text = unquote(text.rsplit("/", 1)[-1])
    return text


def _gvfs_root() -> Path:
    return Path(f"/run/user/{os.getuid()}/gvfs")


def _gvfs_dir_for_uri(uri: str) -> Path | None:
    if not uri.lower().startswith("mtp://"):
        return None
    relative = unquote(uri[6:]).strip("/")
    if not relative:
        return None
    host, *parts = relative.split("/")
    path = _gvfs_root() / f"mtp:host={host}"
    for part in parts:
        path /= part
    return path


def _usb_uri_matches(uri: str, busnum: int, devnum: int) -> bool:
    lowered = uri.lower()
    markers = (
        f"[usb:{busnum:03d},{devnum:03d}]",
        f"[usb:{busnum},{devnum}]",
    )
    return any(marker in lowered for marker in markers)
