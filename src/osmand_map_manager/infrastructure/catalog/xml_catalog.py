"""Adaptateur RemoteCatalog alimenté par un XML déjà obtenu (fixture ou cache)."""

from collections.abc import Sequence
from pathlib import Path

from osmand_map_manager.domain.maps import RemoteMap
from osmand_map_manager.infrastructure.catalog.indexes_parser import parse_get_indexes


class XmlRemoteCatalog:
    """Catalogue hors ligne. Aucun appel réseau."""

    def __init__(self, xml_text: str | bytes) -> None:
        self._maps = tuple(parse_get_indexes(xml_text))

    @classmethod
    def from_path(cls, path: str | Path) -> "XmlRemoteCatalog":
        return cls(Path(path).read_bytes())

    def list_standard_maps(self) -> Sequence[RemoteMap]:
        return self._maps
