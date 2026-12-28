import gc
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication

from osmand_map_manager.application.apply_updates import UpdateReport
from osmand_map_manager.application.ports import UsbDevice
from osmand_map_manager.application.scan_phone import ScanResult
from osmand_map_manager.domain.maps import RemoteMap, UpdatePlan
from osmand_map_manager.ui.app import (
    MTP_RETRY_LIMIT,
    MapManagerApp,
    listen_for_activation,
    notify_running_instance,
    osmand_icon,
    thread_is_running,
)


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _wait_until(qt_app: QApplication, predicate, timeout_ms: int = 5000) -> None:
    elapsed = 0
    while elapsed < timeout_ms:
        qt_app.processEvents()
        if predicate():
            return
        QThread.msleep(20)
        elapsed += 20
    raise AssertionError("délai dépassé")


def _shutdown(manager: MapManagerApp, qt_app: QApplication) -> None:
    manager._timer.stop()
    manager._shutdown_threads()
    manager._tray.hide()
    manager._window.close()
    qt_app.processEvents()


def test_tray_uses_osmand_logo(qt_app: QApplication) -> None:
    icon = osmand_icon()
    assert not icon.isNull()
    manager = MapManagerApp(qt_app)
    try:
        assert not manager._tray.icon().isNull()
        assert not manager._window.windowIcon().isNull()
    finally:
        _shutdown(manager, qt_app)


def test_second_refresh_after_scan_finishes(qt_app: QApplication) -> None:
    manager = MapManagerApp(qt_app)
    try:
        _wait_until(
            qt_app,
            lambda: not manager._scan_busy
            and not thread_is_running(manager._scan_thread),
        )
        assert manager._scan_worker is not None
        gc.collect()
        qt_app.processEvents()
        manager.refresh()
        assert manager._scan_busy
        _wait_until(
            qt_app,
            lambda: not manager._scan_busy
            and not thread_is_running(manager._scan_thread),
        )
        gc.collect()
        qt_app.processEvents()
    finally:
        _shutdown(manager, qt_app)


def test_second_install_can_start_after_first_finishes(
    qt_app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_run(self) -> None:  # noqa: ANN001
        self.finished.emit(UpdateReport(updated=("Andorra_europe.obf",), failed=()))

    monkeypatch.setattr(
        "osmand_map_manager.ui.app.UpdateWorker.run",
        fake_run,
    )
    manager = MapManagerApp(qt_app)
    try:
        _wait_until(
            qt_app,
            lambda: not manager._scan_busy
            and not thread_is_running(manager._scan_thread),
        )
        remote = RemoteMap("Andorra_europe_2.obf.zip", "Andorra_europe", 99)
        manager._start_worker(installs=(remote,))
        _wait_until(
            qt_app,
            lambda: not manager._download_busy
            and not thread_is_running(manager._download_thread),
        )
        _wait_until(
            qt_app,
            lambda: not manager._scan_busy
            and not thread_is_running(manager._scan_thread),
        )
        manager._start_worker(installs=(remote,))
        assert manager._download_busy
        _wait_until(
            qt_app,
            lambda: not manager._download_busy
            and not thread_is_running(manager._download_thread),
        )
    finally:
        _shutdown(manager, qt_app)


def test_replug_reactivates_and_retries_scan(
    qt_app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    phone = {"present": False}
    scans = {"count": 0, "present_scans": 0}

    def fake_find(self) -> UsbDevice | None:  # noqa: ANN001
        if not phone["present"]:
            return None
        return UsbDevice("18d1", "4ee1", "Fairphone", "The Fairphone (Gen. 6)")

    def fake_run(self) -> None:  # noqa: ANN001
        scans["count"] += 1
        if not phone["present"]:
            self.finished.emit(
                ScanResult(
                    phone_present=False,
                    plan=None,
                    error="Aucun Fairphone 6 détecté.",
                )
            )
            return
        if scans["present_scans"] == 0:
            scans["present_scans"] += 1
            self.finished.emit(
                ScanResult(
                    phone_present=True,
                    plan=None,
                    error="MTP pas encore prêt.",
                )
            )
            return
        scans["present_scans"] += 1
        self.finished.emit(
            ScanResult(phone_present=True, plan=UpdatePlan(proposals=()))
        )

    monkeypatch.setattr(
        "osmand_map_manager.ui.app.SysfsDeviceWatcher.find_fairphone",
        fake_find,
    )
    monkeypatch.setattr(
        "osmand_map_manager.ui.app.ScanWorker.run",
        fake_run,
    )
    manager = MapManagerApp(qt_app)
    try:
        _wait_until(
            qt_app,
            lambda: not manager._scan_busy
            and not thread_is_running(manager._scan_thread),
        )
        manager._window.hide()
        phone["present"] = True
        manager._poll_phone()
        assert manager._window.isVisible()
        _wait_until(
            qt_app,
            lambda: scans["present_scans"] >= 1
            and not manager._scan_busy
            and not thread_is_running(manager._scan_thread),
        )
        assert manager._last_scan_ok is False
        manager._poll_phone()
        _wait_until(qt_app, lambda: manager._last_scan_ok)
        assert scans["count"] >= 2
        phone["present"] = False
        manager._poll_phone()
        manager._window.hide()
        phone["present"] = True
        manager._poll_phone()
        assert manager._window.isVisible()
    finally:
        _shutdown(manager, qt_app)


def test_second_launch_activates_running_instance(qt_app: QApplication) -> None:
    manager = MapManagerApp(qt_app)
    key = "osmand-map-manager-test"
    try:
        _wait_until(
            qt_app,
            lambda: not manager._scan_busy
            and not thread_is_running(manager._scan_thread),
        )
        manager._window.hide()
        server = listen_for_activation(manager, key)
        manager._instance_server = server
        assert notify_running_instance(key) is True
        _wait_until(qt_app, lambda: manager._window.isVisible())
        assert manager._window.isVisible()
    finally:
        _shutdown(manager, qt_app)


def test_mtp_retry_stops_after_limit(
    qt_app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    scans = {"count": 0}

    def fake_find(self) -> UsbDevice | None:  # noqa: ANN001
        return UsbDevice("18d1", "4ee1", "Fairphone", "The Fairphone (Gen. 6)")

    def fake_run(self) -> None:  # noqa: ANN001
        scans["count"] += 1
        self.finished.emit(
            ScanResult(
                phone_present=True,
                plan=None,
                error="MTP pas encore prêt.",
            )
        )

    monkeypatch.setattr(
        "osmand_map_manager.ui.app.SysfsDeviceWatcher.find_fairphone",
        fake_find,
    )
    monkeypatch.setattr(
        "osmand_map_manager.ui.app.ScanWorker.run",
        fake_run,
    )
    manager = MapManagerApp(qt_app)
    try:
        _wait_until(
            qt_app,
            lambda: not manager._scan_busy
            and not thread_is_running(manager._scan_thread),
        )
        for _ in range(MTP_RETRY_LIMIT + 3):
            manager._poll_phone()
            _wait_until(
                qt_app,
                lambda: not manager._scan_busy
                and not thread_is_running(manager._scan_thread),
            )
        assert manager._last_scan_ok is False
        assert manager._scan_retries == MTP_RETRY_LIMIT
        stopped_at = scans["count"]
        manager._poll_phone()
        qt_app.processEvents()
        assert scans["count"] == stopped_at
        manager.refresh()
        _wait_until(
            qt_app,
            lambda: not manager._scan_busy
            and not thread_is_running(manager._scan_thread),
        )
        assert scans["count"] == stopped_at + 1
    finally:
        _shutdown(manager, qt_app)
