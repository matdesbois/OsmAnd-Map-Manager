import subprocess

import pytest

from osmand_map_manager.infrastructure.phone.gio import GioError, SubprocessGioClient


def test_gio_timeout_becomes_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(*args, **kwargs):  # noqa: ANN001
        raise subprocess.TimeoutExpired(cmd=["gio", "list"], timeout=1)

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(GioError, match="Délai dépassé"):
        SubprocessGioClient(timeout_s=1).run(["list", "mtp://phone/"])
