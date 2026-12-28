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

    def download(
        self,
        remote: RemoteMap,
        dest_dir: Path,
        progress: object | None = None,
    ) -> Path:
        ...


@dataclass(frozen=True)
class UsbDevice:
    vendor_id: str
    product_id: str
    manufacturer: str
    product: str
    busnum: int | None = None
    devnum: int | None = None


class DeviceWatcher(Protocol):
    """Détecte le Fairphone 6 branché en USB."""

    def find_fairphone(self) -> UsbDevice | None:
        ...


class PhoneStorage(Protocol):
    """Inventaire et remplacement des fichiers OsmAnd sur le téléphone.

    L'adaptateur v1 est MTP. Le fake mémoire sert aux tests.
    """

    def list_files(self) -> Sequence[StoredFile]:
        ...

    def file_size(self, name: str) -> int:
        ...

    def write_file(self, name: str, data: bytes) -> None:
        ...

    def replace_from_path(self, name: str, source: Path) -> None:
        """Remplace un fichier déjà présent à partir d'un ``.obf`` local."""
        ...

    def install_from_path(self, name: str, source: Path) -> None:
        """Installe une carte absente à partir d'un ``.obf`` local."""
        ...
