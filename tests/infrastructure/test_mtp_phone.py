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
        if args[:2] == ["mount", "-l"]:
            return (
                "Volume(0): The Fairphone (Gen. 6)\n"
                f"  Mount(0): The Fairphone (Gen. 6) -> {VOLUME}\n"
            )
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
            if args[:2] == ["mount", "-l"]:
                return "Drive(0): nothing\n"
            return super().run(args)

    with pytest.raises(PhoneStorageError, match="Transfert de fichiers"):
        MtpPhoneStorage.connect(EmptyGio())
