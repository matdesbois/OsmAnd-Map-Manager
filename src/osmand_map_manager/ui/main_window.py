"""Fenêtre principale : inventaire, plan de mise à jour, confirmation."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from osmand_map_manager.application.scan_phone import ScanResult
from osmand_map_manager.domain.maps import MapStatus, UpdatePlan

_STATUS_LABELS = {
    MapStatus.UP_TO_DATE: "À jour",
    MapStatus.UPDATE_AVAILABLE: "Mise à jour disponible",
    MapStatus.UNMATCHED: "Absente du catalogue",
}


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("OsmAnd Map Manager")
        self.resize(760, 420)
        self._plan: UpdatePlan | None = None

        self.status_label = QLabel(
            "Branchez le Fairphone 6, déverrouillez-le et choisissez Transfert de fichiers."
        )
        self.status_label.setObjectName("statusLabel")
        self.status_label.setWordWrap(True)

        self.table = QTableWidget(0, 4)
        self.table.setObjectName("mapsTable")
        self.table.setHorizontalHeaderLabels(
            ["Carte", "Taille locale", "contentSize", "État"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)

        self.refresh_button = QPushButton("Actualiser")
        self.refresh_button.setObjectName("refreshButton")
        self.update_button = QPushButton("Télécharger les mises à jour")
        self.update_button.setObjectName("updateButton")
        self.update_button.setEnabled(False)

        buttons = QHBoxLayout()
        buttons.addWidget(self.refresh_button)
        buttons.addWidget(self.update_button)
        buttons.addStretch()

        layout = QVBoxLayout()
        layout.addWidget(self.status_label)
        layout.addWidget(self.table)
        layout.addLayout(buttons)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

    @property
    def plan(self) -> UpdatePlan | None:
        return self._plan

    def show_scan(self, result: ScanResult) -> None:
        self._plan = result.plan
        self.table.setRowCount(0)
        if result.error:
            self.status_label.setText(result.error)
            self.update_button.setEnabled(False)
            return
        assert result.plan is not None
        updates = len(result.plan.updates)
        if updates:
            self.status_label.setText(
                f"{updates} carte(s) à mettre à jour. "
                "Le transfert vers le téléphone n'est pas encore activé."
            )
        else:
            self.status_label.setText("Les cartes déjà présentes sont à jour.")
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

    def show_progress(self, message: str) -> None:
        self.status_label.setText(message)
