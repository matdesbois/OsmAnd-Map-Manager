"""Point d'entrée Qt : fenêtre, notification, détection du Fairphone 6."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from osmand_map_manager.application.apply_updates import UpdateReport, apply_updates
from osmand_map_manager.application.scan_phone import ScanResult, scan_phone
from osmand_map_manager.domain.maps import UpdatePlan
from osmand_map_manager.infrastructure.catalog.http_catalog import HttpRemoteCatalog
from osmand_map_manager.infrastructure.download.http_downloader import HttpMapDownloader
from osmand_map_manager.infrastructure.phone.gio import SubprocessGioClient
from osmand_map_manager.infrastructure.phone.mtp import MtpPhoneStorage
from osmand_map_manager.infrastructure.usb.sysfs import SysfsDeviceWatcher
from osmand_map_manager.ui.main_window import MainWindow

CACHE_DIR = Path.home() / ".cache" / "osmand-map-manager"


class ScanWorker(QObject):
    finished = Signal(object)

    def __init__(self, catalog: HttpRemoteCatalog) -> None:
        super().__init__()
        self._catalog = catalog
        self._watcher = SysfsDeviceWatcher()

    def run(self) -> None:
        result = scan_phone(
            self._watcher,
            self._catalog,
            lambda: MtpPhoneStorage.connect(SubprocessGioClient()),
        )
        self.finished.emit(result)


class UpdateWorker(QObject):
    progress = Signal(str)
    finished = Signal(object)

    def __init__(self, plan: UpdatePlan) -> None:
        super().__init__()
        self._plan = plan

    def run(self) -> None:
        try:
            phone = MtpPhoneStorage.connect(SubprocessGioClient())
            report = apply_updates(
                self._plan,
                HttpMapDownloader(),
                phone,
                CACHE_DIR / "maps",
                progress=self.progress.emit,
            )
        except Exception as exc:
            self.finished.emit(
                UpdateReport(updated=(), failed=(), error=str(exc))
            )
            return
        self.finished.emit(report)


class MapManagerApp(QObject):
    def __init__(self, qt_app: QApplication) -> None:
        super().__init__()
        self._qt_app = qt_app
        self._catalog = HttpRemoteCatalog(cache_path=CACHE_DIR / "indexes.xml")
        self._window = MainWindow()
        self._phone_was_present = False
        self._scan_thread: QThread | None = None
        self._download_thread: QThread | None = None

        self._tray = QSystemTrayIcon(self._window)
        self._tray.setIcon(qt_app.style().standardIcon(qt_app.style().StandardPixmap.SP_DriveHDIcon))
        self._tray.setToolTip("OsmAnd Map Manager")
        menu = QMenu()
        show_action = QAction("Afficher", menu)
        quit_action = QAction("Quitter", menu)
        show_action.triggered.connect(self._window.show)
        quit_action.triggered.connect(qt_app.quit)
        menu.addAction(show_action)
        menu.addAction(quit_action)
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()

        self._window.refresh_button.clicked.connect(self.refresh)
        self._window.update_button.clicked.connect(self.confirm_update)

        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self._poll_phone)
        self._timer.start()
        self._window.show()
        self.refresh()

    def refresh(self) -> None:
        if self._scan_thread is not None and self._scan_thread.isRunning():
            return
        self._window.show_progress("Lecture du Fairphone et du catalogue…")
        thread = QThread(self)
        worker = ScanWorker(self._catalog)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_scan_finished)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        self._scan_thread = thread
        self._scan_worker = worker
        thread.start()

    def confirm_update(self) -> None:
        plan = self._window.plan
        if plan is None or not plan.updates:
            return
        names = "\n".join(item.local.filename for item in plan.updates)
        answer = QMessageBox.question(
            self._window,
            "Confirmer la mise à jour",
            "Télécharger puis remplacer ces cartes sur le Fairphone ?\n"
            "Fermez OsmAnd avant de continuer. Les autres fichiers ne seront pas touchés.\n\n"
            f"{names}",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._start_update(plan)

    def _start_update(self, plan: UpdatePlan) -> None:
        if self._download_thread is not None and self._download_thread.isRunning():
            return
        thread = QThread(self)
        worker = UpdateWorker(plan)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._window.show_progress)
        worker.finished.connect(self._on_update_finished)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        self._download_thread = thread
        self._download_worker = worker
        thread.start()

    def _on_scan_finished(self, result: ScanResult) -> None:
        self._window.show_scan(result)
        if result.phone_present and not self._phone_was_present:
            self._window.show()
            self._window.raise_()
            updates = len(result.plan.updates) if result.plan is not None else 0
            message = (
                result.error
                or (
                    f"{updates} carte(s) à mettre à jour."
                    if updates
                    else "Fairphone 6 détecté. Cartes à jour."
                )
            )
            self._tray.showMessage("OsmAnd Map Manager", message)
        self._phone_was_present = result.phone_present

    def _on_update_finished(self, report: UpdateReport) -> None:
        if report.ok:
            names = ", ".join(report.updated)
            self._window.show_progress(
                f"Mise à jour terminée : {names}. Relancez OsmAnd pour charger les cartes."
            )
            self.refresh()
            return
        updated = ", ".join(report.updated) if report.updated else "aucune"
        failed = ", ".join(report.failed) if report.failed else "aucune"
        self._window.show_progress(
            f"Mise à jour interrompue. Réussies : {updated}. Échec : {failed}. "
            f"{report.error or ''}".strip()
        )

    def _poll_phone(self) -> None:
        present = SysfsDeviceWatcher().find_fairphone() is not None
        if present and not self._phone_was_present:
            self.refresh()
        elif not present and self._phone_was_present:
            self._phone_was_present = False
            self._window.show_scan(
                ScanResult(
                    phone_present=False,
                    plan=None,
                    error="Fairphone 6 débranché.",
                )
            )

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._window.show()
            self._window.raise_()


def main(argv: list[str] | None = None) -> int:
    qt_app = QApplication(argv if argv is not None else sys.argv)
    qt_app.setQuitOnLastWindowClosed(False)
    manager = MapManagerApp(qt_app)
    qt_app.aboutToQuit.connect(manager._tray.hide)
    return qt_app.exec()
