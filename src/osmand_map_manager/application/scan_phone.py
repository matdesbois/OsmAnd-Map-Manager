"""Cas d'usage : détecter le Fairphone, inventorier, proposer les mises à jour."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from osmand_map_manager.application.ports import DeviceWatcher, PhoneStorage, RemoteCatalog
from osmand_map_manager.application.propose_updates import propose_updates
from osmand_map_manager.domain.maps import UpdatePlan


@dataclass(frozen=True)
class ScanResult:
    phone_present: bool
    plan: UpdatePlan | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.phone_present and self.plan is not None and self.error is None


def scan_phone(
    watcher: DeviceWatcher,
    catalog: RemoteCatalog,
    open_storage: Callable[[], PhoneStorage],
) -> ScanResult:
    device = watcher.find_fairphone()
    if device is None:
        return ScanResult(
            phone_present=False,
            plan=None,
            error="Aucun Fairphone 6 détecté. Branchez-le, déverrouillez-le et choisissez Transfert de fichiers.",
        )
    try:
        phone = open_storage()
        plan = propose_updates(catalog, phone)
    except Exception as exc:  # Les erreurs matériel deviennent un état UI.
        return ScanResult(phone_present=True, plan=None, error=str(exc))
    return ScanResult(phone_present=True, plan=plan)
