"""Point d'entrée de l'application Qt."""

import sys

from PySide6.QtWidgets import QApplication

from osmand_map_manager.ui.main_window import MainWindow


def main(argv: list[str] | None = None) -> int:
    app = QApplication(argv if argv is not None else sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()
