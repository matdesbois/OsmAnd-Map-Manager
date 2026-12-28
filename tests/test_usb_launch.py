import os
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "packaging" / "99-osmand-map-manager.rules"
LAUNCH = ROOT / "packaging" / "usb-launch.sh"
INSTALL = ROOT / "scripts" / "install-usb-launch.sh"
SERVICE = ROOT / "packaging" / "osmand-map-manager-usb.service"


def test_udev_rules_match_fairphone_6_only() -> None:
    text = RULES.read_text(encoding="utf-8")
    assert 'ATTR{idVendor}=="18d1"' in text
    assert 'ATTR{idProduct}=="4ee1"' in text
    assert 'ATTR{idProduct}=="4ee2"' in text
    assert 'ATTR{product}=="The Fairphone (Gen. 6)"' in text
    assert 'TAG+="systemd"' in text
    assert 'ENV{SYSTEMD_WANTS}+="osmand-map-manager-usb.service"' in text
    assert "RUN+=" not in text


def test_usb_launch_script_is_executable() -> None:
    assert LAUNCH.stat().st_mode & stat.S_IXUSR
    assert INSTALL.stat().st_mode & stat.S_IXUSR


def test_usb_service_starts_launch_script() -> None:
    text = SERVICE.read_text(encoding="utf-8")
    assert "Type=oneshot" in text
    assert "ExecStart=/usr/local/lib/osmand-map-manager/usb-launch.sh" in text
    launch = LAUNCH.read_text(encoding="utf-8")
    assert "systemd-run --user --collect" in launch
    install = INSTALL.read_text(encoding="utf-8")
    assert "osmand-map-manager-usb.service" in install
    assert "systemctl daemon-reload" in install


def test_usb_launch_dry_run_reads_config(tmp_path: Path) -> None:
    conf = tmp_path / "usb.conf"
    fake_bin = tmp_path / "osmand-map-manager"
    fake_bin.write_text("#!/bin/sh\n", encoding="utf-8")
    fake_bin.chmod(0o755)
    conf.write_text(
        f"OSMAND_MAP_MANAGER_USER={os.environ.get('USER', 'ubuntu')}\n"
        f"OSMAND_MAP_MANAGER_BIN={fake_bin}\n",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["OSMAND_MAP_MANAGER_USB_CONF"] = str(conf)
    env["OSMAND_USB_LAUNCH_DRY_RUN"] = "1"
    completed = subprocess.run(
        ["sh", str(LAUNCH)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    # Sans session graphique active, le script sort sans rien lancer.
    assert completed.returncode == 0
    if "user=" in completed.stdout:
        assert f"bin={fake_bin}" in completed.stdout
