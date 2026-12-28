from collections.abc import Sequence
from pathlib import Path

import pytest

from osmand_map_manager.infrastructure.phone.gio import GioError
from osmand_map_manager.infrastructure.phone.mtp import MtpPhoneStorage, PhoneStorageError

VOLUME = "mtp://Fairphone_The_Fairphone__Gen._6__4ccdc74f/"
STORAGE = VOLUME + "Espace%20de%20stockage%20interne%20partag%C3%A9"
OSMAND = STORAGE + "/Android/data/net.osmand/files"


class FakeGio:
    def __init__(self) -> None:
        self.files = {
            "World_basemap_mini.obf": 72_773_393,
            "France_ile-de-france_europe.obf": 715_083_610,
            "France_normandy_europe.obf": 483_073_560,
            "itinerary.gpx": 42,
        }
        self.supports_move = True

    def run(self, args: Sequence[str]) -> str:
        if args[:2] in (["mount", "-l"], ["mount", "-li"]):
            return (
                "Volume(0): The Fairphone (Gen. 6)\n"
                f"  activation_root={VOLUME}\n"
                f"  Mount(0): The Fairphone (Gen. 6) -> {VOLUME}\n"
            )
        if args[0] == "mount" and len(args) == 2:
            return ""
        if args[0] == "list":
            uri = args[1].rstrip("/")
            if uri == VOLUME.rstrip("/"):
                return "Espace de stockage interne partagé\n"
            if uri == OSMAND:
                return "\n".join(self.files) + "\n"
            raise GioError(f"list failed: {uri}")
        if args[0] == "info":
            uri = args[-1]
            name = uri.rsplit("/", 1)[-1]
            if name not in self.files:
                raise GioError(f"missing {name}")
            return f"standard::size: {self.files[name]}\n"
        if args[0] == "copy":
            source = Path(args[1])
            dest_name = args[2].rsplit("/", 1)[-1]
            if not source.is_file():
                raise GioError(f"missing local {source}")
            self.files[dest_name] = source.stat().st_size
            return ""
        if args[0] == "remove":
            name = args[1].rsplit("/", 1)[-1]
            if name not in self.files:
                raise GioError(f"missing {name}")
            del self.files[name]
            return ""
        if args[0] == "move":
            if not self.supports_move:
                raise GioError("move unsupported")
            src_name = args[1].rsplit("/", 1)[-1]
            dest_name = args[2].rsplit("/", 1)[-1]
            if src_name not in self.files:
                raise GioError(f"missing {src_name}")
            self.files[dest_name] = self.files.pop(src_name)
            return ""
        raise GioError(f"unsupported {args}")


def test_mtp_lists_osmand_files_and_sizes() -> None:
    phone = MtpPhoneStorage.connect(FakeGio())
    listed = {item.name: item.size_bytes for item in phone.list_files()}
    assert listed["World_basemap_mini.obf"] == 72_773_393
    assert listed["France_normandy_europe.obf"] == 483_073_560
    assert phone.file_size("itinerary.gpx") == 42


def test_mtp_write_bytes_is_refused() -> None:
    phone = MtpPhoneStorage.connect(FakeGio())
    with pytest.raises(PhoneStorageError, match="replace_from_path"):
        phone.write_file("France_normandy_europe.obf", b"nope")


def test_mtp_replace_from_path_updates_existing_map(tmp_path: Path) -> None:
    gio = FakeGio()
    phone = MtpPhoneStorage.connect(gio)
    source = tmp_path / "France_normandy_europe.obf"
    source.write_bytes(b"new-map-bytes")
    phone.replace_from_path("France_normandy_europe.obf", source)
    assert gio.files["France_normandy_europe.obf"] == len(b"new-map-bytes")
    assert "France_normandy_europe.obf.part" not in gio.files
    assert gio.files["itinerary.gpx"] == 42


def test_mtp_replace_falls_back_when_move_fails(tmp_path: Path) -> None:
    gio = FakeGio()
    gio.supports_move = False
    phone = MtpPhoneStorage.connect(gio)
    source = tmp_path / "France_normandy_europe.obf"
    source.write_bytes(b"fallback-bytes")
    phone.replace_from_path("France_normandy_europe.obf", source)
    assert gio.files["France_normandy_europe.obf"] == len(b"fallback-bytes")


def test_mtp_install_from_path_adds_missing_map(tmp_path: Path) -> None:
    gio = FakeGio()
    phone = MtpPhoneStorage.connect(gio)
    source = tmp_path / "Andorra_europe.obf"
    source.write_bytes(b"andorra-bytes")
    phone.install_from_path("Andorra_europe.obf", source)
    assert gio.files["Andorra_europe.obf"] == len(b"andorra-bytes")
    assert "Andorra_europe.obf.part" not in gio.files
    assert gio.files["France_normandy_europe.obf"] == 483_073_560


def test_mtp_install_refuses_existing_map(tmp_path: Path) -> None:
    phone = MtpPhoneStorage.connect(FakeGio())
    source = tmp_path / "France_normandy_europe.obf"
    source.write_bytes(b"nope")
    with pytest.raises(PhoneStorageError, match="déjà présente"):
        phone.install_from_path("France_normandy_europe.obf", source)


def test_mtp_replace_refuses_missing_map(tmp_path: Path) -> None:
    phone = MtpPhoneStorage.connect(FakeGio())
    source = tmp_path / "Andorra_europe.obf"
    source.write_bytes(b"nope")
    with pytest.raises(PhoneStorageError, match="absente"):
        phone.replace_from_path("Andorra_europe.obf", source)


def test_mtp_missing_volume_is_actionable() -> None:
    class EmptyGio(FakeGio):
        def run(self, args: Sequence[str]) -> str:
            if args[:2] in (["mount", "-l"], ["mount", "-li"]):
                return "Drive(0): nothing\n"
            return super().run(args)

    with pytest.raises(PhoneStorageError, match="Transfert de fichiers"):
        MtpPhoneStorage.connect(EmptyGio())


def test_mtp_mounts_unmounted_fairphone_volume() -> None:
    mounted = {"done": False}

    class UnmountedGio(FakeGio):
        def run(self, args: Sequence[str]) -> str:
            if args[:2] == ["mount", "-li"]:
                if mounted["done"]:
                    return super().run(args)
                return (
                    "Volume(0): The Fairphone (Gen. 6)\n"
                    f"  activation_root={VOLUME}\n"
                    "  can_mount=1\n"
                )
            if args[0] == "mount" and len(args) == 2:
                mounted["done"] = True
                return ""
            return super().run(args)

    phone = MtpPhoneStorage.connect(UnmountedGio())
    assert mounted["done"] is True
    assert phone.file_size("World_basemap_mini.obf") == 72_773_393


def test_mtp_accepts_usb_uri_for_connected_fairphone() -> None:
    from osmand_map_manager.application.ports import UsbDevice

    usb_volume = "mtp://[usb:002,013]/"

    class UsbUriGio(FakeGio):
        def run(self, args: Sequence[str]) -> str:
            if args[:2] == ["mount", "-li"]:
                return (
                    "Volume(0): Android\n"
                    f"  activation_root={usb_volume}\n"
                    f"  Mount(0): Android -> {usb_volume}\n"
                )
            if args[0] == "list":
                uri = args[1].rstrip("/")
                if uri == usb_volume.rstrip("/"):
                    return "Espace de stockage interne partagé\n"
                if uri == (
                    usb_volume
                    + "Espace%20de%20stockage%20interne%20partag%C3%A9"
                    + "/Android/data/net.osmand/files"
                ):
                    return "\n".join(self.files) + "\n"
            if args[0] in {"info", "copy", "remove", "move"}:
                rewritten = list(args)
                rewritten[-1] = rewritten[-1].replace(usb_volume, VOLUME)
                if args[0] == "copy":
                    rewritten[2] = rewritten[2].replace(usb_volume, VOLUME)
                return super().run(rewritten)
            return super().run(args)

    device = UsbDevice(
        "18d1",
        "4ee1",
        "Fairphone",
        "The Fairphone (Gen. 6)",
        busnum=2,
        devnum=13,
    )
    phone = MtpPhoneStorage.connect(UsbUriGio(), device)
    assert phone.file_size("itinerary.gpx") == 42


def test_mtp_retries_empty_list_after_mount(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "osmand_map_manager.infrastructure.phone.mtp.LIST_RETRY_DELAY_S",
        0,
    )
    lists = {"count": 0}

    class EmptyThenReadyGio(FakeGio):
        def run(self, args: Sequence[str]) -> str:
            if args[0] == "list" and args[1].rstrip("/") == VOLUME.rstrip("/"):
                lists["count"] += 1
                if lists["count"] == 1:
                    return ""
            return super().run(args)

    phone = MtpPhoneStorage.connect(EmptyThenReadyGio())
    assert lists["count"] >= 2
    assert phone.file_size("World_basemap_mini.obf") == 72_773_393


def test_mtp_falls_back_to_gvfs_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "osmand_map_manager.infrastructure.phone.mtp.LIST_RETRY_DELAY_S",
        0,
    )
    host = tmp_path / "mtp:host=Fairphone_The_Fairphone__Gen._6__4ccdc74f"
    storage = host / "Espace de stockage interne partagé"
    osmand = storage / "Android" / "data" / "net.osmand" / "files"
    osmand.mkdir(parents=True)
    (osmand / "World_basemap_mini.obf").write_bytes(b"abc")
    monkeypatch.setattr(
        "osmand_map_manager.infrastructure.phone.mtp._gvfs_root",
        lambda: tmp_path,
    )

    class FailingListGio(FakeGio):
        def run(self, args: Sequence[str]) -> str:
            if args[0] == "list":
                raise GioError("volume not mounted")
            if args[0] == "info":
                raise GioError("volume not mounted")
            return super().run(args)

    phone = MtpPhoneStorage.connect(FailingListGio())
    listed = {item.name: item.size_bytes for item in phone.list_files()}
    assert listed["World_basemap_mini.obf"] == 3
