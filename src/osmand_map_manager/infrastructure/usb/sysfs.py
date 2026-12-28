"""Détection Fairphone 6 via sysfs USB.

Le VID/PID ``18d1:4ee1`` est partagé avec d'autres appareils Android.
L'identification retient aussi ``iProduct`` : ``The Fairphone (Gen. 6)``.
"""

from pathlib import Path

from osmand_map_manager.application.ports import UsbDevice

FAIRPHONE_VENDOR_ID = "18d1"
FAIRPHONE_PRODUCT_IDS = frozenset({"4ee1", "4ee2"})
FAIRPHONE_PRODUCT_MARKERS = (
    "the fairphone (gen. 6)",
    "fairphone (gen. 6)",
    "fairphone 6",
)


class SysfsDeviceWatcher:
    def __init__(self, sysfs_usb: Path | str = "/sys/bus/usb/devices") -> None:
        self._sysfs_usb = Path(sysfs_usb)

    def find_fairphone(self) -> UsbDevice | None:
        if not self._sysfs_usb.is_dir():
            return None
        for device_dir in sorted(self._sysfs_usb.iterdir()):
            device = _read_usb_device(device_dir)
            if device is not None and is_fairphone_6(device):
                return device
        return None


def is_fairphone_6(device: UsbDevice) -> bool:
    vendor = device.vendor_id.lower()
    product_id = device.product_id.lower()
    product = device.product.strip().lower()
    manufacturer = device.manufacturer.strip().lower()
    if vendor != FAIRPHONE_VENDOR_ID or product_id not in FAIRPHONE_PRODUCT_IDS:
        return False
    if any(marker in product for marker in FAIRPHONE_PRODUCT_MARKERS):
        return True
    return manufacturer == "fairphone" and "gen. 6" in product


def _read_usb_device(device_dir: Path) -> UsbDevice | None:
    vendor = _read_text(device_dir / "idVendor")
    product_id = _read_text(device_dir / "idProduct")
    if not vendor or not product_id:
        return None
    return UsbDevice(
        vendor_id=vendor.lower(),
        product_id=product_id.lower(),
        manufacturer=_read_text(device_dir / "manufacturer") or "",
        product=_read_text(device_dir / "product") or "",
        busnum=_read_int(device_dir / "busnum"),
        devnum=_read_int(device_dir / "devnum"),
    )


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def _read_int(path: Path) -> int | None:
    text = _read_text(path)
    if text is None:
        return None
    try:
        return int(text)
    except ValueError:
        return None
