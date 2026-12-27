"""Parseur de l'index XML OsmAnd ``get_indexes``."""

from osmand_map_manager.infrastructure.catalog.indexes_parser import parse_get_indexes
from osmand_map_manager.infrastructure.catalog.xml_catalog import XmlRemoteCatalog

__all__ = ["XmlRemoteCatalog", "parse_get_indexes"]
