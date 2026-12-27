from pathlib import Path

from osmand_map_manager.application.propose_updates import propose_updates
from osmand_map_manager.domain.maps import MapStatus
from osmand_map_manager.infrastructure.catalog.xml_catalog import XmlRemoteCatalog
from osmand_map_manager.infrastructure.phone.memory import InMemoryPhoneStorage

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "get_indexes_reduced.xml"


def test_memory_phone_lists_sizes_without_real_device() -> None:
    phone = InMemoryPhoneStorage(
        sizes={
            "World_basemap_mini.obf": 72_773_393,
            "France_ile-de-france_europe.obf": 715_083_610,
            "itinerary.gpx": 42,
        }
    )
    names = {item.name: item.size_bytes for item in phone.list_files()}
    assert names["World_basemap_mini.obf"] == 72_773_393
    assert phone.file_size("itinerary.gpx") == 42


def test_memory_phone_write_stays_in_memory() -> None:
    phone = InMemoryPhoneStorage()
    phone.write_file("osmand-mtp-write-test.txt", b"mtp-write-test")
    assert phone.read_file("osmand-mtp-write-test.txt") == b"mtp-write-test"
    assert phone.file_size("osmand-mtp-write-test.txt") == len(b"mtp-write-test")


def test_propose_updates_uses_present_maps_and_content_size() -> None:
    catalog = XmlRemoteCatalog.from_path(FIXTURE)
    phone = InMemoryPhoneStorage(
        sizes={
            "World_basemap_mini.obf": 72_773_393,
            "France_ile-de-france_europe.obf": 715_083_610,
            "France_normandy_europe.obf": 483_073_560,
            "voice": 1,
        }
    )
    plan = propose_updates(catalog, phone)
    by_key = {item.local.key: item.status for item in plan.proposals}
    assert by_key["World_basemap_mini"] is MapStatus.UP_TO_DATE
    assert by_key["France_ile-de-france_europe"] is MapStatus.UPDATE_AVAILABLE
    assert by_key["France_normandy_europe"] is MapStatus.UPDATE_AVAILABLE
    assert "Andorra_europe" not in by_key
