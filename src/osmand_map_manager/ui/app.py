"""Point d'entrée Qt : fenêtre, notification, détection du Fairphone 6."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from osmand_map_manager.application.apply_updates import (
    UpdateReport,
    apply_installs,
    apply_updates,
)
from osmand_map_manager.application.scan_phone import ScanResult, scan_phone
from osmand_map_manager.domain.maps import RemoteMap, UpdatePlan
from osmand_map_manager.infrastructure.catalog.http_catalog import HttpRemoteCatalog
from osmand_map_manager.infrastructure.download.http_downloader import HttpMapDownloader
from osmand_map_manager.infrastructure.phone.gio import SubprocessGioClient
from osmand_map_manager.infrastructure.phone.mtp import MtpPhoneStorage
from osmand_map_manager.infrastructure.usb.sysfs import SysfsDeviceWatcher
from osmand_map_manager.ui.main_window import MainWindow

CACHE_DIR = Path.home() / ".cache" / "osmand-map-manager"
INSTANCE_KEY = "osmand-map-manager"
MTP_RETRY_LIMIT = 5
ASSETS_DIR = Path(__file__).resolve().parent / "assets"


def osmand_icon() -> QIcon:
    for name in ("osmand.png", "osmand.svg"):
        icon = QIcon(str(ASSETS_DIR / name))
        if not icon.isNull():
            return icon
    return QIcon()


def join_thread(thread: QThread | None) -> None:
    """Attend la fin d'un QThread encore référencé. Un objet déjà détruit est ignoré."""
    if thread is None:
        return
    try:
        thread.quit()
        thread.wait(10000)
    except RuntimeError:
        return


def thread_is_running(thread: QThread | None) -> bool:
    if thread is None:
        return False
    try:
        return thread.isRunning()
    except RuntimeError:
        return False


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
            lambda: MtpPhoneStorage.connect(
                SubprocessGioClient(),
                self._watcher.find_fairphone(),
            ),
        )
        self.finished.emit(result)


class UpdateWorker(QObject):
    progress = Signal(str)
    bytes_progress = Signal(int, int)
    finished = Signal(object)

    def __init__(
        self,
        plan: UpdatePlan | None = None,
        installs: tuple[RemoteMap, ...] = (),
    ) -> None:
        super().__init__()
        self._plan = plan
        self._installs = installs

    def run(self) -> None:
        try:
            phone = MtpPhoneStorage.connect(SubprocessGioClient())
            downloader = HttpMapDownloader()
            dest = CACHE_DIR / "maps"
            if self._installs:
                report = apply_installs(
                    self._installs,
                    downloader,
                    phone,
                    dest,
                    progress=self.progress.emit,
                    byte_progress=self.bytes_progress.emit,
                )
            else:
                assert self._plan is not None
                report = apply_updates(
                    self._plan,
                    downloader,
                    phone,
                    dest,
                    progress=self.progress.emit,
                    byte_progress=self.bytes_progress.emit,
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
        self._last_scan_ok = False
        self._scan_retries = 0
        self._scan_busy = False
        self._download_busy = False
        self._scan_thread: QThread | None = None
        self._scan_worker: ScanWorker | None = None
        self._download_thread: QThread | None = None
        self._download_worker: UpdateWorker | None = None

        icon = osmand_icon()
        self._window.setWindowIcon(icon)
        self._tray = QSystemTrayIcon(self._window)
        self._tray.setIcon(icon)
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
        self._window.install_button.clicked.connect(self.confirm_install)

        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self._poll_phone)
        self._timer.start()
        self._window.show()
        qt_app.aboutToQuit.connect(self._shutdown_threads)
        self.refresh()

    def refresh(self) -> None:
        if self._scan_busy or thread_is_running(self._scan_thread):
            return
        self._scan_retries = 0
        self._start_scan()

    def _start_scan(self) -> None:
        if self._scan_busy or thread_is_running(self._scan_thread):
            return
        self._scan_busy = True
        self._window.set_busy("Lecture du Fairphone et du catalogue…")
        thread = QThread(self)
        worker = ScanWorker(self._catalog)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_scan_finished)
        worker.finished.connect(thread.quit)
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

    def confirm_install(self) -> None:
        remotes = self._window.selected_installs()
        if not remotes:
            return
        names = "\n".join(remote.key + ".obf" for remote in remotes)
        answer = QMessageBox.question(
            self._window,
            "Confirmer l'installation",
            "Télécharger puis installer ces cartes sur le Fairphone ?\n"
            "Fermez OsmAnd avant de continuer.\n\n"
            f"{names}",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._start_worker(installs=remotes)

    def _start_update(self, plan: UpdatePlan) -> None:
        self._start_worker(plan=plan)

    def _start_worker(
        self,
        plan: UpdatePlan | None = None,
        installs: tuple[RemoteMap, ...] = (),
    ) -> None:
        if self._download_busy or thread_is_running(self._download_thread):
            return
        self._download_busy = True
        self._window.set_busy("Préparation du transfert…")
        thread = QThread(self)
        worker = UpdateWorker(plan=plan, installs=installs)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._window.show_progress)
        worker.bytes_progress.connect(self._window.set_byte_progress)
        worker.finished.connect(self._on_update_finished)
        worker.finished.connect(thread.quit)
        self._download_thread = thread
        self._download_worker = worker
        thread.start()

    def _shutdown_threads(self) -> None:
        join_thread(self._scan_thread)
        join_thread(self._download_thread)

    def _on_scan_finished(self, result: ScanResult) -> None:
        self._scan_busy = False
        self._window.hide_progress()
        self._window.show_scan(result)
        self._last_scan_ok = result.ok
        if result.ok or not result.phone_present:
            self._scan_retries = 0
        else:
            self._scan_retries += 1
        if result.phone_present and not self._phone_was_present:
            self._activate_window()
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
        self._download_busy = False
        self._window.hide_progress()
        if report.ok:
            names = ", ".join(report.updated)
            self._window.show_progress(
                f"Opération terminée : {names}. Relancez OsmAnd pour charger les cartes."
            )
            self.refresh()
            return
        updated = ", ".join(report.updated) if report.updated else "aucune"
        failed = ", ".join(report.failed) if report.failed else "aucune"
        self._window.show_progress(
            f"Opération interrompue. Réussies : {updated}. Échec : {failed}. "
            f"{report.error or ''}".strip()
        )

    def _poll_phone(self) -> None:
        present = SysfsDeviceWatcher().find_fairphone() is not None
        if present and not self._phone_was_present:
            self._activate_window()
            self.refresh()
        elif (
            present
            and not self._last_scan_ok
            and self._scan_retries < MTP_RETRY_LIMIT
        ):
            self._start_scan()
        elif not present and self._phone_was_present:
            self._phone_was_present = False
            self._last_scan_ok = False
            self._scan_retries = 0
            self._window.show_scan(
                ScanResult(
                    phone_present=False,
                    plan=None,
                    error="Fairphone 6 débranché.",
                )
            )

    def _activate_window(self) -> None:
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.activate_window()

    def activate_window(self) -> None:
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()
        self.refresh()


def notify_running_instance(key: str = INSTANCE_KEY) -> bool:
    socket = QLocalSocket()
    socket.connectToServer(key)
    if not socket.waitForConnected(300):
        return False
    socket.write(b"activate\n")
    socket.flush()
    socket.waitForBytesWritten(300)
    socket.disconnectFromServer()
    return True


def listen_for_activation(manager: MapManagerApp, key: str = INSTANCE_KEY) -> QLocalServer:
    QLocalServer.removeServer(key)
    server = QLocalServer(manager)
    if not server.listen(key):
        raise RuntimeError(f"Impossible d'écouter l'instance unique : {server.errorString()}")

    def _on_connection() -> None:
        connection = server.nextPendingConnection()
        if connection is None:
            return
        connection.readyRead.connect(manager.activate_window)
        if connection.bytesAvailable():
            manager.activate_window()

    server.newConnection.connect(_on_connection)
    return server


def main(argv: list[str] | None = None) -> int:
    qt_app = QApplication(argv if argv is not None else sys.argv)
    qt_app.setWindowIcon(osmand_icon())
    qt_app.setQuitOnLastWindowClosed(False)
    if notify_running_instance():
        return 0
    manager = MapManagerApp(qt_app)
    manager._instance_server = listen_for_activation(manager)
    qt_app.aboutToQuit.connect(manager._tray.hide)
    return qt_app.exec()
