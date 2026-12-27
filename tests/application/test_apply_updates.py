from pathlib import Path

from osmand_map_manager.application.apply_updates import apply_installs, apply_updates
from osmand_map_manager.domain.maps import (
    LocalMap,
    MapStatus,
    RemoteMap,
    UpdatePlan,
    UpdateProposal,
)
from osmand_map_manager.infrastructure.phone.memory import InMemoryPhoneStorage


class FakeDownloader:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload
        self.calls: list[str] = []

    def download(
        self,
        remote: RemoteMap,
        dest_dir: Path,
        progress: object | None = None,
    ) -> Path:
        self.calls.append(remote.catalog_name)
        dest_dir.mkdir(parents=True, exist_ok=True)
        path = dest_dir / f"{remote.key}.obf"
        path.write_bytes(self.payload)
        if callable(progress):
            progress(len(self.payload), len(self.payload))
        return path


def _plan(content_size: int) -> UpdatePlan:
    return UpdatePlan(
        proposals=(
            UpdateProposal(
                local=LocalMap(
                    "France_normandy_europe.obf",
                    "France_normandy_europe",
                    10,
                ),
                remote=RemoteMap(
                    "France_normandy_europe_2.obf.zip",
                    "France_normandy_europe",
                    content_size,
                ),
                status=MapStatus.UPDATE_AVAILABLE,
            ),
        )
    )


def test_apply_updates_replaces_existing_map(tmp_path: Path) -> None:
    payload = b"updated-map"
    phone = InMemoryPhoneStorage(sizes={"France_normandy_europe.obf": 10})
    report = apply_updates(
        _plan(len(payload)),
        FakeDownloader(payload),
        phone,
        tmp_path,
    )
    assert report.ok
    assert report.updated == ("France_normandy_europe.obf",)
    assert phone.file_size("France_normandy_europe.obf") == len(payload)
    assert phone.read_file("France_normandy_europe.obf") == payload


def test_apply_updates_stops_on_size_mismatch(tmp_path: Path) -> None:
    phone = InMemoryPhoneStorage(sizes={"France_normandy_europe.obf": 10})
    report = apply_updates(
        _plan(99),
        FakeDownloader(b"short"),
        phone,
        tmp_path,
    )
    assert report.ok is False
    assert report.failed == ("France_normandy_europe.obf",)
    assert phone.file_size("France_normandy_europe.obf") == 10


def test_apply_installs_adds_missing_map(tmp_path: Path) -> None:
    payload = b"andorra-map"
    phone = InMemoryPhoneStorage(sizes={"World_basemap_mini.obf": 10})
    remote = RemoteMap("Andorra_europe_2.obf.zip", "Andorra_europe", len(payload))
    report = apply_installs(
        (remote,),
        FakeDownloader(payload),
        phone,
        tmp_path,
    )
    assert report.ok
    assert report.updated == ("Andorra_europe.obf",)
    assert phone.read_file("Andorra_europe.obf") == payload
