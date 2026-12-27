from osmand_map_manager.domain.naming import (
    is_standard_obf_filename,
    local_obf_filename,
    normalize_map_name,
)


def test_normalize_catalog_zip_strips_version_and_extensions() -> None:
    assert (
        normalize_map_name("France_ile-de-france_europe_2.obf.zip")
        == "France_ile-de-france_europe"
    )


def test_normalize_extracted_obf_strips_version_suffix() -> None:
    assert (
        normalize_map_name("France_normandy_europe_2.obf") == "France_normandy_europe"
    )


def test_normalize_local_obf_without_suffix() -> None:
    assert normalize_map_name("World_basemap_mini.obf") == "World_basemap_mini"
    assert (
        normalize_map_name("France_ile-de-france_europe.obf")
        == "France_ile-de-france_europe"
    )


def test_normalize_uses_basename_only() -> None:
    assert (
        normalize_map_name("/tmp/maps/Andorra_europe_2.obf.zip") == "Andorra_europe"
    )


def test_local_obf_filename_matches_osmand_install_name() -> None:
    assert (
        local_obf_filename("France_ile-de-france_europe_2.obf.zip")
        == "France_ile-de-france_europe.obf"
    )


def test_standard_obf_filename_excludes_roads_and_wiki() -> None:
    assert is_standard_obf_filename("France_normandy_europe.obf")
    assert not is_standard_obf_filename("Andorra_europe.road.obf")
    assert not is_standard_obf_filename("Andorra_europe.wiki.obf")
    assert not is_standard_obf_filename("itinerary.gpx")
