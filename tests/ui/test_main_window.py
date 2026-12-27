import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from osmand_map_manager.application.scan_phone import ScanResult
from osmand_map_manager.domain.maps import (
    LocalMap,
    MapStatus,
    RemoteMap,
    UpdatePlan,
    UpdateProposal,
)
from osmand_map_manager.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_main_window_shows_update_plan(qt_app: QApplication) -> None:
    window = MainWindow()
    plan = UpdatePlan(
        proposals=(
            UpdateProposal(
                local=LocalMap("France_normandy_europe.obf", "France_normandy_europe", 10),
                remote=RemoteMap(
                    "France_normandy_europe_2.obf.zip",
                    "France_normandy_europe",
                    20,
                ),
                status=MapStatus.UPDATE_AVAILABLE,
            ),
        )
    )
    window.show_scan(ScanResult(phone_present=True, plan=plan))
    assert window.table.rowCount() == 1
    assert window.update_button.isEnabled()
    window.close()
