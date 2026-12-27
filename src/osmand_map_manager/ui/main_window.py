"""Fenêtre principale du squelette, sans détection USB réelle."""

from PySide6.QtWidgets import QLabel, QMainWindow, QVBoxLayout, QWidget


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("OsmAnd Map Manager")
        self.resize(560, 240)

        title = QLabel("OsmAnd Map Manager")
        title.setObjectName("titleLabel")

        status = QLabel(
            "Squelette v1 — Fairphone 6, MTP, cartes standard déjà présentes.\n"
            "La détection USB n'est pas encore branchée.\n"
            "Aucune carte n'est téléchargée, aucune écriture n'est faite sur le téléphone."
        )
        status.setObjectName("statusLabel")
        status.setWordWrap(True)

        layout = QVBoxLayout()
        layout.addWidget(title)
        layout.addWidget(status)
        layout.addStretch()

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)
