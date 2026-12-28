from pathlib import Path

from osmand_map_manager.infrastructure.usb.sysfs import SysfsDeviceWatcher, is_fairphone_6
from osmand_map_manager.application.ports import UsbDevice


def _write_device(
    root: Path,
    name: str,
    *,
    vendor: str,
    product_id: str,
    manufacturer: str,
    product: str,
) -> None:
    device = root / name
    device.mkdir()
    (device / "idVendor").write_text(vendor + "\n", encoding="utf-8")
    (device / "idProduct").write_text(product_id + "\n", encoding="utf-8")
    (device / "manufacturer").write_text(manufacturer + "\n", encoding="utf-8")
    (device / "product").write_text(product + "\n", encoding="utf-8")
    (device / "busnum").write_text("2\n", encoding="utf-8")
    (device / "devnum").write_text("13\n", encoding="utf-8")


def test_detects_measured_fairphone_6(tmp_path: Path) -> None:
    _write_device(
        tmp_path,
        "2-1",
        vendor="18d1",
        product_id="4ee1",
        manufacturer="Fairphone",
        product="The Fairphone (Gen. 6)",
    )
    found = SysfsDeviceWatcher(tmp_path).find_fairphone()
    assert found is not None
    assert found.product == "The Fairphone (Gen. 6)"
    assert found.vendor_id == "18d1"
    assert found.product_id == "4ee1"
    assert found.busnum == 2
    assert found.devnum == 13


def test_ignores_google_mtp_device_with_same_vid_pid(tmp_path: Path) -> None:
    _write_device(
        tmp_path,
        "2-1",
        vendor="18d1",
        product_id="4ee1",
        manufacturer="Google",
        product="Pixel",
    )
    assert SysfsDeviceWatcher(tmp_path).find_fairphone() is None


def test_fairphone_identity_requires_product_string() -> None:
    device = UsbDevice(
        vendor_id="18d1",
        product_id="4ee1",
        manufacturer="Fairphone",
        product="The Fairphone (Gen. 6)",
    )
    assert is_fairphone_6(device)
