"""Cas d'usage : télécharger puis remplacer les cartes déjà présentes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from osmand_map_manager.application.ports import MapDownloader, PhoneStorage
from osmand_map_manager.domain.maps import UpdatePlan
from osmand_map_manager.domain.naming import local_obf_filename


@dataclass(frozen=True)
class UpdateReport:
    updated: tuple[str, ...]
    failed: tuple[str, ...]
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and not self.failed


def apply_updates(
    plan: UpdatePlan,
    downloader: MapDownloader,
    phone: PhoneStorage,
    dest_dir: Path,
    progress: Callable[[str], None] | None = None,
) -> UpdateReport:
    updated: list[str] = []
    failed: list[str] = []
    updates = plan.updates
    if not updates:
        return UpdateReport(updated=(), failed=(), error="Aucune carte à mettre à jour.")

    for index, proposal in enumerate(updates, start=1):
        remote = proposal.remote
        if remote is None:
            failed.append(proposal.local.filename)
            continue
        local_name = proposal.local.filename
        if progress is not None:
            progress(
                f"Mise à jour {index}/{len(updates)} : téléchargement de {remote.catalog_name}"
            )
        try:
            downloaded = downloader.download(remote, dest_dir)
            expected_name = local_obf_filename(remote.catalog_name)
            if downloaded.name != expected_name:
                raise RuntimeError(
                    f"Nom local inattendu {downloaded.name}, attendu {expected_name}."
                )
            if downloaded.stat().st_size != remote.content_size:
                raise RuntimeError(
                    f"Taille téléchargée {downloaded.stat().st_size} différente de "
                    f"contentSize {remote.content_size} pour {local_name}."
                )
            if progress is not None:
                progress(f"Mise à jour {index}/{len(updates)} : transfert de {local_name}")
            phone.replace_from_path(local_name, downloaded)
            written = phone.file_size(local_name)
            if written != remote.content_size:
                raise RuntimeError(
                    f"Taille sur le téléphone {written} différente de contentSize "
                    f"{remote.content_size} pour {local_name}."
                )
        except Exception as exc:
            failed.append(local_name)
            return UpdateReport(
                updated=tuple(updated),
                failed=tuple(failed),
                error=str(exc),
            )
        updated.append(local_name)

    return UpdateReport(updated=tuple(updated), failed=tuple(failed))
