"""Exécution des commandes ``gio`` pour MTP."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from typing import Protocol


class GioError(Exception):
    """Échec d'une commande gio / gvfs."""


class GioClient(Protocol):
    def run(self, args: Sequence[str]) -> str:
        ...


class SubprocessGioClient:
    def run(self, args: Sequence[str]) -> str:
        command = ["gio", *args]
        try:
            completed = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
            )
        except FileNotFoundError as exc:
            raise GioError(
                "La commande gio est introuvable. Installez gvfs-backends."
            ) from exc
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()
            raise GioError(detail or f"gio a échoué ({completed.returncode}).")
        return completed.stdout
