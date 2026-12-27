from pathlib import Path

from osmand_map_manager.infrastructure.catalog.indexes_parser import parse_get_indexes
from osmand_map_manager.infrastructure.catalog.xml_catalog import XmlRemoteCatalog

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "get_indexes_reduced.xml"


def test_parser_keeps_only_standard_region_maps() -> None:
    maps = parse_get_indexes(FIXTURE.read_bytes())
    names = [item.catalog_name for item in maps]
    assert names == [
        "Andorra_europe_2.obf.zip",
        "France_ile-de-france_europe_2.obf.zip",
        "France_normandy_europe_2.obf.zip",
        "World_basemap_mini_2.obf.zip",
    ]


def test_parser_reads_content_size_and_normalized_key() -> None:
    maps = {item.key: item for item in parse_get_indexes(FIXTURE.read_text(encoding="utf-8"))}
    andorra = maps["Andorra_europe"]
    assert andorra.content_size == 9_900_991
    assert andorra.container_size == 5_718_610
    assert andorra.date == "01.12.2026"
    assert andorra.timestamp_ms == 1_796_083_200_000
    assert maps["France_ile-de-france_europe"].content_size == 717_173_842
    assert maps["World_basemap_mini"].content_size == 72_773_393


def test_xml_catalog_port_lists_fixture_without_network() -> None:
    catalog = XmlRemoteCatalog.from_path(FIXTURE)
    keys = {item.key for item in catalog.list_standard_maps()}
    assert "Andorra_europe" in keys
    assert "Andorra_europe.road" not in keys
    assert len(keys) == 4
