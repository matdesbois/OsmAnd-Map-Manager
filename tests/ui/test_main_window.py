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
    window.set_byte_progress(5, 10)
    assert window.progress_bar.value() == 5
    window.close()


def test_main_window_lists_installable_maps(qt_app: QApplication) -> None:
    window = MainWindow()
    plan = UpdatePlan(
        proposals=(),
        installable=(
            RemoteMap("Andorra_europe_2.obf.zip", "Andorra_europe", 99, date="01.12.2026"),
        ),
    )
    window.show_scan(ScanResult(phone_present=True, plan=plan))
    assert window.install_table.rowCount() == 1
    window.install_table.selectRow(0)
    assert window.install_button.isEnabled()
    assert window.selected_installs()[0].key == "Andorra_europe"
    window.set_busy("Installation…")
    assert not window.install_button.isEnabled()
    window.hide_progress()
    assert window.install_button.isEnabled()
    window.close()
