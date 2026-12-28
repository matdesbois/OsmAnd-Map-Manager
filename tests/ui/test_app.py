import gc
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication

from osmand_map_manager.application.apply_updates import UpdateReport
from osmand_map_manager.domain.maps import RemoteMap
from osmand_map_manager.ui.app import (
    MapManagerApp,
    listen_for_activation,
    notify_running_instance,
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


def test_second_refresh_after_scan_finishes(qt_app: QApplication) -> None:
    manager = MapManagerApp(qt_app)
    try:
        _wait_until(qt_app, lambda: not manager._scan_busy)
        assert manager._scan_worker is not None
        gc.collect()
        qt_app.processEvents()
        manager.refresh()
        assert manager._scan_busy
        _wait_until(qt_app, lambda: not manager._scan_busy)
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
        _wait_until(qt_app, lambda: not manager._scan_busy)
        remote = RemoteMap("Andorra_europe_2.obf.zip", "Andorra_europe", 99)
        manager._start_worker(installs=(remote,))
        _wait_until(qt_app, lambda: not manager._download_busy)
        _wait_until(qt_app, lambda: not manager._scan_busy)
        manager._start_worker(installs=(remote,))
        assert manager._download_busy
        _wait_until(qt_app, lambda: not manager._download_busy)
    finally:
        _shutdown(manager, qt_app)


def test_second_launch_activates_running_instance(qt_app: QApplication) -> None:
    manager = MapManagerApp(qt_app)
    key = "osmand-map-manager-test"
    try:
        _wait_until(qt_app, lambda: not manager._scan_busy)
        manager._window.hide()
        server = listen_for_activation(manager, key)
        manager._instance_server = server
        assert notify_running_instance(key) is True
        _wait_until(qt_app, lambda: manager._window.isVisible())
        assert manager._window.isVisible()
    finally:
        _shutdown(manager, qt_app)
