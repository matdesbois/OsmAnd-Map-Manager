"""Ports : le domaine et l'application ne dépendent pas de MTP ni du réseau."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from osmand_map_manager.domain.maps import RemoteMap


@dataclass(frozen=True)
class StoredFile:
    name: str
    size_bytes: int


class RemoteCatalog(Protocol):
    """Liste des cartes standard publiées par OsmAnd."""

    def list_standard_maps(self) -> Sequence[RemoteMap]:
        ...


class MapDownloader(Protocol):
    """Télécharge un zip OsmAnd, vérifie les tailles, extrait le ``.obf`` local."""

    def download(self, remote: RemoteMap, dest_dir: Path) -> Path:
        ...


class PhoneStorage(Protocol):
    """Inventaire (et plus tard écriture) des fichiers OsmAnd sur le téléphone.

    L'adaptateur v1 visé est MTP. Ce squelette ne fournit qu'un fake mémoire.
    """

    def list_files(self) -> Sequence[StoredFile]:
        ...

    def file_size(self, name: str) -> int:
        ...

    def write_file(self, name: str, data: bytes) -> None:
        """Écriture prévue pour plus tard. Le fake reste en mémoire."""
        ...
