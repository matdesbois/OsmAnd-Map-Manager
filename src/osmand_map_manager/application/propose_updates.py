"""Cas d'usage : inventorier le téléphone et proposer les mises à jour."""

from osmand_map_manager.application.ports import PhoneStorage, RemoteCatalog
from osmand_map_manager.domain.maps import LocalMap, UpdatePlan
from osmand_map_manager.domain.naming import is_standard_obf_filename, normalize_map_name
from osmand_map_manager.domain.update_plan import plan_updates


def propose_updates(catalog: RemoteCatalog, phone: PhoneStorage) -> UpdatePlan:
    local_maps = [
        LocalMap(
            filename=stored.name,
            key=normalize_map_name(stored.name),
            size_bytes=stored.size_bytes,
        )
        for stored in phone.list_files()
        if is_standard_obf_filename(stored.name)
    ]
    return plan_updates(local_maps, catalog.list_standard_maps())
