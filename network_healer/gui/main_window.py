"""Durum ve teşhis ekranı."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, Optional

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from network_healer.common import contract as c
from network_healer.common.eventlog import EventLog

from . import texts as T
from .backend.base import Backend, ERROR_SERVICE_UNAVAILABLE
from .repair_dialog import RepairDialog
from .widgets import FAIL, OK, PENDING, RUNNING, SKIPPED, UNKNOWN, StatusIcon, StatusRow, muted_label

LAYER_KIND = {
    c.LAYER_OK: OK,
    c.LAYER_FAIL: FAIL,
    c.LAYER_SKIPPED: SKIPPED,
    c.LAYER_UNKNOWN: UNKNOWN,
}


class MainWindow(QMainWindow):
    def __init__(self, backend: Backend, log: EventLog, parent=None) -> None:
        super().__init__(parent)
        self.backend = backend
        self.log = log
        self.report: Optional[c.DiagnosisReport] = None
        self.available = True
        self.checking = False
        self.repair_dialog: Optional[RepairDialog] = None
        self._last_shown = None       # (overall, failed_layer) — ölçüm günlüğü için
        self._details_visible = False

        self.setWindowTitle(T.APP_NAME)
        self.setMinimumSize(500, 560)
        root = QWidget()
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(14)

        # Mock bandı (yalnızca sahte serviste)
        self.scenario_box: Optional[QComboBox] = None
        if getattr(backend, "name", "") == "mock":
            lay.addWidget(self._build_mock_bar())

        # Büyük durum bandı
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        self.banner_icon = StatusIcon(RUNNING, 44)
        self.banner_title = QLabel(T.STATUS_CHECKING_TITLE)
        bf = self.banner_title.font()
        bf.setPointSize(bf.pointSize() + 6)
        bf.setBold(True)
        self.banner_title.setFont(bf)
        self.banner_text = QLabel(T.STATUS_CHECKING_TEXT)
        self.banner_text.setWordWrap(True)
        btext = QVBoxLayout()
        btext.setSpacing(4)
        btext.addWidget(self.banner_title)
        btext.addWidget(self.banner_text)
        blay = QHBoxLayout(self.banner)
        blay.setContentsMargins(16, 14, 16, 14)
        blay.setSpacing(14)
        blay.addWidget(self.banner_icon, 0, Qt.AlignTop)
        blay.addLayout(btext, 1)
        lay.addWidget(self.banner)

        # Katmanlar
        card = QFrame()
        card.setObjectName("card")
        clay = QVBoxLayout(card)
        clay.setContentsMargins(12, 6, 12, 6)
        clay.setSpacing(0)
        self.rows: Dict[str, StatusRow] = {}
        for i, layer in enumerate(c.LAYERS):
            if i:
                sep = QFrame()
                sep.setObjectName("sep")
                sep.setFixedHeight(1)
                clay.addWidget(sep)
            row = StatusRow(T.LAYER_NAMES[layer], T.LAYER_HINTS[layer])
            row.set_state(PENDING, "")
            self.rows[layer] = row
            clay.addWidget(row)
        lay.addWidget(card)

        meta = QHBoxLayout()
        self.last_check = muted_label(T.LAST_CHECK_NEVER, -1)
        self.details_btn = QToolButton()
        self.details_btn.setText(T.DETAILS_SHOW)
        self.details_btn.setAutoRaise(True)
        self.details_btn.setCursor(Qt.PointingHandCursor)
        self.details_btn.clicked.connect(self.toggle_details)
        meta.addWidget(self.last_check, 1)
        meta.addWidget(self.details_btn)
        lay.addLayout(meta)

        lay.addStretch(1)

        # Düğmeler
        self.recheck_btn = QPushButton(T.BTN_RECHECK)
        self.recheck_btn.clicked.connect(self.recheck)
        self.repair_btn = QPushButton(T.BTN_REPAIR)
        self.repair_btn.setObjectName("primary")
        self.repair_btn.setMinimumHeight(40)
        self.repair_btn.setMinimumWidth(150)
        self.repair_btn.clicked.connect(self.open_repair)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.recheck_btn)
        buttons.addWidget(self.repair_btn)
        lay.addLayout(buttons)

        backend.status_changed.connect(self.on_status)
        backend.availability_changed.connect(self.on_availability)
        backend.backend_error.connect(self.on_backend_error)
        self._refresh_buttons()

    # --- mock -------------------------------------------------------------------
    def _build_mock_bar(self) -> QFrame:
        from network_healer.mock.engine import SCENARIOS

        bar = QFrame()
        bar.setObjectName("mockbar")
        h = QHBoxLayout(bar)
        h.setContentsMargins(10, 6, 10, 6)
        label = QLabel(T.MOCK_BANNER_SHORT)
        label.setToolTip(T.MOCK_BANNER)
        f = label.font()
        f.setBold(True)
        label.setFont(f)
        self.scenario_box = QComboBox()
        self.scenario_box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.scenario_box.setMinimumContentsLength(18)
        for key, sc in SCENARIOS.items():
            self.scenario_box.addItem(sc.title, key)
        current = self.backend.engine.scenario_name  # type: ignore[attr-defined]
        self.scenario_box.setCurrentIndex(self.scenario_box.findData(current))
        self.scenario_box.currentIndexChanged.connect(self._scenario_changed)
        h.addWidget(label)
        h.addWidget(QLabel(T.MOCK_SCENARIO))
        h.addWidget(self.scenario_box, 1)
        return bar

    def _scenario_changed(self, _index: int) -> None:
        key = self.scenario_box.currentData()
        self.log.write("mock_scenario", scenario=key)
        self.backend.set_scenario(key)  # type: ignore[attr-defined]

    # --- durum ------------------------------------------------------------------
    def on_status(self, report: c.DiagnosisReport) -> None:
        self.report = report
        self.checking = False
        self.available = True
        self.last_check.setText(T.LAST_CHECK.format(time=datetime.now().strftime("%H:%M:%S")))

        for layer in c.LAYERS:
            res = report.layer(layer)
            row = self.rows[layer]
            if res is None:
                row.set_state(UNKNOWN, T.LAYER_STATUS[c.LAYER_UNKNOWN])
                continue
            row.set_state(LAYER_KIND.get(res.status, UNKNOWN), T.LAYER_STATUS.get(res.status, ""))
            if self._details_visible:
                row.subtitle.setText(res.detail or T.LAYER_HINTS[layer])

        if report.overall == c.OVERALL_OK:
            self._set_banner(OK, T.STATUS_OK_TITLE, T.STATUS_OK_TEXT, "ok")
        elif report.overall == c.OVERALL_FAULT and report.failed_layer:
            self._set_banner(FAIL, T.FAULT_TITLES[report.failed_layer],
                             T.FAULT_TEXTS[report.failed_layer], "fault")
        else:
            self._set_banner(UNKNOWN, T.STATUS_UNKNOWN_TITLE, T.STATUS_UNKNOWN_TEXT, "unknown")

        shown = (report.overall, report.failed_layer)
        if shown != self._last_shown:
            self._last_shown = shown
            if report.overall == c.OVERALL_FAULT:
                self.log.write("fault_shown", failed_layer=report.failed_layer,
                               report_ts=report.timestamp)
            elif report.overall == c.OVERALL_OK:
                self.log.write("healthy_shown", report_ts=report.timestamp)
            else:
                self.log.write("unknown_shown", report_ts=report.timestamp)
        self._refresh_buttons()

    def on_availability(self, available: bool) -> None:
        self.available = available
        if not available:
            self.checking = False
            self._set_banner(FAIL, T.STATUS_SERVICE_DOWN_TITLE, T.STATUS_SERVICE_DOWN_TEXT, "fault")
            for row in self.rows.values():
                row.set_state(PENDING, "")
            self._last_shown = None
        self._refresh_buttons()

    def on_backend_error(self, kind: str, message: str) -> None:
        if self.repair_dialog is None:
            self.log.write("backend_error", error=kind, message=message)
        if kind == ERROR_SERVICE_UNAVAILABLE:
            self.on_availability(False)
        elif self.checking:
            self.checking = False
            self._set_banner(UNKNOWN, T.STATUS_UNKNOWN_TITLE, T.STATUS_UNKNOWN_TEXT, "unknown")
            self._refresh_buttons()

    def _set_banner(self, kind: str, title: str, text: str, state: str) -> None:
        self.banner_icon.set_kind(kind)
        self.banner_title.setText(title)
        self.banner_text.setText(text)
        self.banner.setProperty("state", state)
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)
        self.banner.setAccessibleName("%s. %s" % (title, text))

    def _refresh_buttons(self) -> None:
        busy = self.repair_dialog is not None
        has_fault = self.report is not None and self.report.overall != c.OVERALL_OK
        self.recheck_btn.setEnabled(self.available and not busy and not self.checking)
        can_repair = self.available and not busy and has_fault
        self.repair_btn.setEnabled(can_repair)
        if not self.available:
            self.repair_btn.setToolTip(T.TIP_REPAIR_DISABLED_SERVICE)
        elif not has_fault:
            self.repair_btn.setToolTip(T.TIP_REPAIR_DISABLED_OK)
        else:
            self.repair_btn.setToolTip(T.TIP_REPAIR)
        if can_repair:
            self.repair_btn.setDefault(True)

    def toggle_details(self) -> None:
        self._details_visible = not self._details_visible
        self.details_btn.setText(T.DETAILS_HIDE if self._details_visible else T.DETAILS_SHOW)
        for layer, row in self.rows.items():
            res = self.report.layer(layer) if self.report else None
            if self._details_visible and res is not None and res.detail:
                row.subtitle.setText(res.detail)
            else:
                row.subtitle.setText(T.LAYER_HINTS[layer])

    # --- eylemler ---------------------------------------------------------------
    def recheck(self) -> None:
        self.checking = True
        self._set_banner(RUNNING, T.STATUS_CHECKING_TITLE, T.STATUS_CHECKING_TEXT, "checking")
        self._refresh_buttons()
        self.log.write("recheck_clicked")
        self.backend.diagnose()

    def open_repair(self) -> None:
        if self.repair_dialog is not None:
            return
        dlg = RepairDialog(self.backend, self.log, self)
        self.repair_dialog = dlg
        dlg.finished.connect(self._repair_closed)
        self._refresh_buttons()
        dlg.open()
        dlg.begin()

    def _repair_closed(self, _result: int) -> None:
        dlg = self.repair_dialog
        self.repair_dialog = None
        if dlg is not None:
            try:
                self.backend.repair_event.disconnect(dlg.on_event)
                self.backend.backend_error.disconnect(dlg.on_backend_error)
            except TypeError:
                pass
            dlg.deleteLater()
        self._refresh_buttons()
        if self.available:
            self.backend.diagnose()
