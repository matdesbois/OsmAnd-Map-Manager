from osmand_map_manager.domain.maps import LocalMap, MapStatus, RemoteMap
from osmand_map_manager.domain.update_plan import plan_updates


def _remote(key: str, content_size: int, date: str = "01.12.2026") -> RemoteMap:
    return RemoteMap(
        catalog_name=f"{key}_2.obf.zip",
        key=key,
        content_size=content_size,
        date=date,
    )


def _local(key: str, size_bytes: int) -> LocalMap:
    return LocalMap(filename=f"{key}.obf", key=key, size_bytes=size_bytes)


def test_same_size_as_content_size_is_up_to_date() -> None:
    plan = plan_updates(
        [_local("World_basemap_mini", 72_773_393)],
        [_remote("World_basemap_mini", 72_773_393, date="30.09.2026")],
    )
    assert len(plan.up_to_date) == 1
    assert plan.updates == ()
    assert plan.proposals[0].status is MapStatus.UP_TO_DATE


def test_different_size_proposes_update_even_if_dates_exist() -> None:
    plan = plan_updates(
        [_local("France_ile-de-france_europe", 715_083_610)],
        [_remote("France_ile-de-france_europe", 717_173_842)],
    )
    assert len(plan.updates) == 1
    assert plan.updates[0].local.filename == "France_ile-de-france_europe.obf"
    assert plan.updates[0].remote is not None
    assert plan.updates[0].remote.content_size == 717_173_842


def test_catalog_maps_absent_from_phone_are_listed_as_installable() -> None:
    plan = plan_updates(
        [_local("World_basemap_mini", 72_773_393)],
        [
            _remote("World_basemap_mini", 72_773_393),
            _remote("Andorra_europe", 9_900_991),
        ],
    )
    keys = {item.local.key for item in plan.proposals}
    assert keys == {"World_basemap_mini"}
    assert plan.updates == ()
    assert [item.key for item in plan.installable] == ["Andorra_europe"]


def test_local_map_missing_from_catalog_is_unmatched() -> None:
    plan = plan_updates(
        [_local("Carte_inconnue", 123)],
        [_remote("Andorra_europe", 9_900_991)],
    )
    assert len(plan.unmatched) == 1
    assert plan.unmatched[0].remote is None
