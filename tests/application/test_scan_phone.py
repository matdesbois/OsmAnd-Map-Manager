from pathlib import Path

from osmand_map_manager.application.ports import UsbDevice
from osmand_map_manager.application.scan_phone import scan_phone
from osmand_map_manager.domain.maps import MapStatus
from osmand_map_manager.infrastructure.catalog.xml_catalog import XmlRemoteCatalog
from osmand_map_manager.infrastructure.phone.memory import InMemoryPhoneStorage

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "get_indexes_reduced.xml"


class _Watcher:
    def __init__(self, device: UsbDevice | None) -> None:
        self._device = device

    def find_fairphone(self) -> UsbDevice | None:
        return self._device


def test_scan_without_phone() -> None:
    result = scan_phone(
        _Watcher(None),
        XmlRemoteCatalog.from_path(FIXTURE),
        lambda: InMemoryPhoneStorage(),
    )
    assert result.phone_present is False
    assert result.plan is None
    assert result.error is not None


def test_scan_builds_update_plan() -> None:
    device = UsbDevice("18d1", "4ee1", "Fairphone", "The Fairphone (Gen. 6)")
    phone = InMemoryPhoneStorage(
        sizes={
            "World_basemap_mini.obf": 72_773_393,
            "France_normandy_europe.obf": 483_073_560,
        }
    )
    result = scan_phone(
        _Watcher(device),
        XmlRemoteCatalog.from_path(FIXTURE),
        lambda: phone,
    )
    assert result.ok
    assert result.plan is not None
    by_key = {item.local.key: item.status for item in result.plan.proposals}
    assert by_key["World_basemap_mini"] is MapStatus.UP_TO_DATE
    assert by_key["France_normandy_europe"] is MapStatus.UPDATE_AVAILABLE
