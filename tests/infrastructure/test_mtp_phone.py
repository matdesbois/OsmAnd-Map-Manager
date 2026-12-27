from collections.abc import Sequence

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
        raise GioError(f"unsupported {args}")


def test_mtp_lists_osmand_files_and_sizes() -> None:
    phone = MtpPhoneStorage.connect(FakeGio())
    listed = {item.name: item.size_bytes for item in phone.list_files()}
    assert listed["World_basemap_mini.obf"] == 72_773_393
    assert listed["France_normandy_europe.obf"] == 483_073_560
    assert phone.file_size("itinerary.gpx") == 42


def test_mtp_write_is_refused() -> None:
    phone = MtpPhoneStorage.connect(FakeGio())
    with pytest.raises(PhoneStorageError, match="écriture MTP"):
        phone.write_file("France_normandy_europe.obf", b"nope")


def test_mtp_missing_volume_is_actionable() -> None:
    class EmptyGio(FakeGio):
        def run(self, args: Sequence[str]) -> str:
            if args[:2] == ["mount", "-l"]:
                return "Drive(0): nothing\n"
            return super().run(args)

    with pytest.raises(PhoneStorageError, match="Transfert de fichiers"):
        MtpPhoneStorage.connect(EmptyGio())
