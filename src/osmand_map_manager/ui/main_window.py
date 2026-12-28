"""Fenêtre principale : inventaire, cartes installables, progression."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from osmand_map_manager.application.scan_phone import ScanResult
from osmand_map_manager.domain.maps import MapStatus, RemoteMap, UpdatePlan
from osmand_map_manager.domain.naming import local_obf_filename

_STATUS_LABELS = {
    MapStatus.UP_TO_DATE: "À jour",
    MapStatus.UPDATE_AVAILABLE: "Mise à jour disponible",
    MapStatus.UNMATCHED: "Absente du catalogue",
}


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("OsmAnd Map Manager")
        self.resize(860, 620)
        self._plan: UpdatePlan | None = None

        self.status_label = QLabel(
            "Branchez le Fairphone 6, déverrouillez-le et choisissez Transfert de fichiers."
        )
        self.status_label.setObjectName("statusLabel")
        self.status_label.setWordWrap(True)

        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("progressBar")
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.hide()

        self.table = QTableWidget(0, 4)
        self.table.setObjectName("mapsTable")
        self.table.setHorizontalHeaderLabels(
            ["Carte", "Taille locale", "contentSize", "État"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)

        self.install_filter = QLineEdit()
        self.install_filter.setObjectName("installFilter")
        self.install_filter.setPlaceholderText("Filtrer les cartes à installer…")

        self.install_table = QTableWidget(0, 3)
        self.install_table.setObjectName("installTable")
        self.install_table.setHorizontalHeaderLabels(
            ["Carte", "contentSize", "Date"]
        )
        self.install_table.horizontalHeader().setStretchLastSection(True)
        self.install_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.install_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.install_table.setSelectionMode(
            QTableWidget.SelectionMode.ExtendedSelection
        )

        self.refresh_button = QPushButton("Actualiser")
        self.refresh_button.setObjectName("refreshButton")
        self.update_button = QPushButton("Mettre à jour les cartes")
        self.update_button.setObjectName("updateButton")
        self.update_button.setEnabled(False)
        self.install_button = QPushButton("Installer la sélection")
        self.install_button.setObjectName("installButton")
        self.install_button.setEnabled(False)

        buttons = QHBoxLayout()
        buttons.addWidget(self.refresh_button)
        buttons.addWidget(self.update_button)
        buttons.addWidget(self.install_button)
        buttons.addStretch()

        layout = QVBoxLayout()
        layout.addWidget(self.status_label)
        layout.addWidget(self.progress_bar)
        layout.addWidget(QLabel("Cartes déjà présentes"))
        layout.addWidget(self.table)
        layout.addWidget(QLabel("Cartes absentes, proposées à l'installation"))
        layout.addWidget(self.install_filter)
        layout.addWidget(self.install_table)
        layout.addLayout(buttons)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

        self.install_filter.textChanged.connect(self._filter_installable)
        self.install_table.itemSelectionChanged.connect(self._sync_install_button)

    @property
    def plan(self) -> UpdatePlan | None:
        return self._plan

    def selected_installs(self) -> tuple[RemoteMap, ...]:
        if self._plan is None:
            return ()
        selected_keys = {
            item.data(Qt.ItemDataRole.UserRole)
            for item in self.install_table.selectedItems()
            if item.column() == 0
        }
        return tuple(
            remote for remote in self._plan.installable if remote.key in selected_keys
        )

    def show_scan(self, result: ScanResult) -> None:
        self._plan = result.plan
        self.table.setRowCount(0)
        self.install_table.setRowCount(0)
        self.hide_progress()
        if result.error:
            self.status_label.setText(result.error)
            self.update_button.setEnabled(False)
            self.install_button.setEnabled(False)
            return
        assert result.plan is not None
        updates = len(result.plan.updates)
        installable = len(result.plan.installable)
        if updates:
            self.status_label.setText(
                f"{updates} carte(s) à mettre à jour, "
                f"{installable} carte(s) disponibles à installer. "
                "Fermez OsmAnd avant de confirmer."
            )
        else:
            self.status_label.setText(
                f"Les cartes déjà présentes sont à jour. "
                f"{installable} carte(s) disponibles à installer."
            )
        self.update_button.setEnabled(updates > 0)
        for proposal in result.plan.proposals:
            row = self.table.rowCount()
            self.table.insertRow(row)
            remote_size = (
                str(proposal.remote.content_size) if proposal.remote is not None else "—"
            )
            values = [
                proposal.local.filename,
                str(proposal.local.size_bytes),
                remote_size,
                _STATUS_LABELS[proposal.status],
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, column, item)
        for remote in result.plan.installable:
            row = self.install_table.rowCount()
            self.install_table.insertRow(row)
            values = [
                local_obf_filename(remote.catalog_name),
                str(remote.content_size),
                remote.date or "—",
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, remote.key)
                self.install_table.setItem(row, column, item)
        self._filter_installable(self.install_filter.text())
        self._sync_install_button()

    def show_progress(self, message: str) -> None:
        self.status_label.setText(message)

    def set_busy(self, message: str) -> None:
        self.status_label.setText(message)
        self.progress_bar.show()
        self.progress_bar.setRange(0, 0)
        self.update_button.setEnabled(False)
        self.install_button.setEnabled(False)
        self.refresh_button.setEnabled(False)

    def set_byte_progress(self, received: int, total: int) -> None:
        self.progress_bar.show()
        if total <= 0:
            self.progress_bar.setRange(0, 0)
            return
        self.progress_bar.setRange(0, total)
        self.progress_bar.setValue(min(received, total))

    def hide_progress(self) -> None:
        self.progress_bar.hide()
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        self.refresh_button.setEnabled(True)
        updates = self._plan is not None and bool(self._plan.updates)
        self.update_button.setEnabled(updates)
        self._sync_install_button()

    def _filter_installable(self, text: str) -> None:
        needle = text.strip().lower()
        for row in range(self.install_table.rowCount()):
            item = self.install_table.item(row, 0)
            name = item.text().lower() if item is not None else ""
            self.install_table.setRowHidden(row, bool(needle) and needle not in name)

    def _sync_install_button(self) -> None:
        self.install_button.setEnabled(bool(self.selected_installs()))
