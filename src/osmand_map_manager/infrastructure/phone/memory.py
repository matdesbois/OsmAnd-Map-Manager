"""Fake PhoneStorage en mémoire. Aucune écriture sur un téléphone réel."""

from collections.abc import Mapping, Sequence
from pathlib import Path

from osmand_map_manager.application.ports import StoredFile


class InMemoryPhoneStorage:
    """Téléphone factice. Les tailles peuvent être fournies sans allouer les octets."""

    def __init__(
        self,
        files: Mapping[str, bytes] | None = None,
        sizes: Mapping[str, int] | None = None,
    ) -> None:
        self._files: dict[str, bytes] = dict(files or {})
        self._sizes: dict[str, int] = {
            name: len(data) for name, data in self._files.items()
        }
        if sizes:
            for name, size in sizes.items():
                self._sizes[name] = size
                self._files.setdefault(name, b"")

    def list_files(self) -> Sequence[StoredFile]:
        return tuple(
            StoredFile(name=name, size_bytes=self._sizes[name])
            for name in sorted(self._sizes)
        )

    def file_size(self, name: str) -> int:
        return self._sizes[name]

    def write_file(self, name: str, data: bytes) -> None:
        self._files[name] = data
        self._sizes[name] = len(data)

    def replace_from_path(self, name: str, source: Path) -> None:
        if name not in self._sizes:
            raise FileNotFoundError(f"Carte absente du téléphone factice : {name}")
        self.write_file(name, source.read_bytes())

    def install_from_path(self, name: str, source: Path) -> None:
        if name in self._sizes:
            raise FileExistsError(f"Carte déjà présente sur le téléphone factice : {name}")
        self.write_file(name, source.read_bytes())

    def read_file(self, name: str) -> bytes:
        return self._files[name]
