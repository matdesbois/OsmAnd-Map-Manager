"""Parseur de ``get_indexes``, limité aux cartes standard ``region type=map``."""

from xml.etree import ElementTree

from osmand_map_manager.domain.maps import RemoteMap
from osmand_map_manager.domain.naming import normalize_map_name


def parse_get_indexes(xml_text: str | bytes) -> list[RemoteMap]:
    """Extrait les cartes standard. Ignore roads-only, wiki, voix, extra, deleted_map."""
    root = ElementTree.fromstring(xml_text)
    maps: list[RemoteMap] = []
    for element in root:
        if element.tag != "region":
            continue
        if element.get("type") != "map":
            continue
        name = element.get("name") or ""
        if not _is_standard_catalog_name(name):
            continue
        content_size = _optional_int(element.get("contentSize"))
        if content_size is None:
            continue
        maps.append(
            RemoteMap(
                catalog_name=name,
                key=normalize_map_name(name),
                content_size=content_size,
                date=element.get("date"),
                container_size=_optional_int(element.get("containerSize")),
                timestamp_ms=_optional_int(element.get("timestamp")),
            )
        )
    return maps


def _is_standard_catalog_name(name: str) -> bool:
    lowered = name.lower()
    if not lowered.endswith(".obf.zip"):
        return False
    if lowered.endswith(".road.obf.zip") or lowered.endswith(".wiki.obf.zip"):
        return False
    return True


def _optional_int(value: str | None) -> int | None:
    if value is None or value == "":
        return None
    return int(value)
