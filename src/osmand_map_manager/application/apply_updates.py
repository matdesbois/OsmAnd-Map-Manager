"""Cas d'usage : télécharger puis mettre à jour ou installer des cartes."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from osmand_map_manager.application.ports import MapDownloader, PhoneStorage
from osmand_map_manager.domain.maps import RemoteMap, UpdatePlan
from osmand_map_manager.domain.naming import local_obf_filename

ProgressFn = Callable[[str], None]
ByteProgressFn = Callable[[int, int], None]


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
    progress: ProgressFn | None = None,
    byte_progress: ByteProgressFn | None = None,
) -> UpdateReport:
    remotes = []
    names = []
    for proposal in plan.updates:
        if proposal.remote is None:
            return UpdateReport(
                updated=(),
                failed=(proposal.local.filename,),
                error=f"Catalogue manquant pour {proposal.local.filename}.",
            )
        remotes.append(proposal.remote)
        names.append(proposal.local.filename)
    if not remotes:
        return UpdateReport(updated=(), failed=(), error="Aucune carte à mettre à jour.")
    return _apply_maps(
        remotes,
        names,
        downloader,
        phone,
        dest_dir,
        install=False,
        progress=progress,
        byte_progress=byte_progress,
        action="Mise à jour",
    )


def apply_installs(
    remotes: Sequence[RemoteMap],
    downloader: MapDownloader,
    phone: PhoneStorage,
    dest_dir: Path,
    progress: ProgressFn | None = None,
    byte_progress: ByteProgressFn | None = None,
) -> UpdateReport:
    if not remotes:
        return UpdateReport(updated=(), failed=(), error="Aucune carte à installer.")
    names = [local_obf_filename(remote.catalog_name) for remote in remotes]
    return _apply_maps(
        remotes,
        names,
        downloader,
        phone,
        dest_dir,
        install=True,
        progress=progress,
        byte_progress=byte_progress,
        action="Installation",
    )


def _apply_maps(
    remotes: Sequence[RemoteMap],
    names: Sequence[str],
    downloader: MapDownloader,
    phone: PhoneStorage,
    dest_dir: Path,
    *,
    install: bool,
    progress: ProgressFn | None,
    byte_progress: ByteProgressFn | None,
    action: str,
) -> UpdateReport:
    done: list[str] = []
    failed: list[str] = []
    for index, (remote, local_name) in enumerate(zip(remotes, names, strict=True), start=1):
        if progress is not None:
            progress(
                f"{action} {index}/{len(remotes)} : téléchargement de {remote.catalog_name}"
            )
        try:
            downloaded = downloader.download(remote, dest_dir, progress=byte_progress)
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
                progress(f"{action} {index}/{len(remotes)} : transfert de {local_name}")
            if byte_progress is not None:
                byte_progress(0, 0)
            if install:
                phone.install_from_path(local_name, downloaded)
            else:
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
                updated=tuple(done),
                failed=tuple(failed),
                error=str(exc),
            )
        done.append(local_name)
    return UpdateReport(updated=tuple(done), failed=tuple(failed))
