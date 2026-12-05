"""“Ağ Onar” akışı: adım ilerlemesi, onay ve iptal pencereleri, sonuç."""

from __future__ import annotations

import time
from typing import Dict, Optional

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from network_healer.common import contract as c
from network_healer.common.eventlog import EventLog

from . import texts as T
from .backend.base import (
    Backend,
    ERROR_BUSY,
    ERROR_NOT_AUTHORIZED,
)
from .widgets import FAIL, OK, PENDING, RUNNING, SKIPPED, UNKNOWN, WAITING, StatusIcon, StatusRow, muted_label

RESULT_ICON = {
    c.OUTCOME_FIXED: OK,
    c.OUTCOME_NOT_FIXED: FAIL,
    c.OUTCOME_CANCELLED: SKIPPED,
    c.OUTCOME_DECLINED: UNKNOWN,
    c.OUTCOME_ROLLED_BACK: FAIL,
    c.OUTCOME_NOT_AUTHORIZED: FAIL,
    c.OUTCOME_ERROR: FAIL,
}


DIALOG_WIDTH = 520


def fmt_seconds(ms: int) -> str:
    return ("%.1f" % (ms / 1000.0)).replace(".", ",")


class RepairDialog(QDialog):
    #: onarım bittiğinde (outcome)
    repair_finished = pyqtSignal(str)

    def __init__(self, backend: Backend, log: EventLog, parent=None) -> None:
        super().__init__(parent)
        self.backend = backend
        self.log = log
        self.outcome: Optional[str] = None
        self.confirm_box: Optional[QMessageBox] = None
        self.cancel_box: Optional[QMessageBox] = None
        # "Durdurulsun mu?" açıkken gelen onay isteği; cevaba göre gösterilir ya da atlanır
        self._pending_confirm: Optional[str] = None
        self._started_at = time.monotonic()
        self._cancel_requested = False

        self.setWindowTitle(T.REPAIR_TITLE)
        self.setModal(True)
        self.setFixedWidth(DIALOG_WIDTH)

        self.title_label = title = QLabel(T.REPAIR_TITLE)
        f = title.font()
        f.setPointSize(f.pointSize() + 4)
        f.setBold(True)
        title.setFont(f)
        intro = muted_label(T.REPAIR_INTRO, 0)

        self.rows: Dict[str, StatusRow] = {}
        steps_box = QFrame()
        steps_box.setObjectName("card")
        steps_layout = QVBoxLayout(steps_box)
        steps_layout.setContentsMargins(12, 6, 12, 6)
        for step in c.REPAIR_STEPS:
            row = StatusRow(T.STEP_NAMES[step], T.STEP_NOTES[step])
            row.set_state(PENDING, T.STEP_STATE_PENDING)
            self.rows[step] = row
            steps_layout.addWidget(row)

        self.status_line = QLabel(T.STARTING)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # belirsiz ilerleme
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.elapsed = muted_label(T.ELAPSED.format(seconds="0,0"), -1)

        # Sonuç alanı (bitene kadar gizli)
        self.result_box = QFrame()
        self.result_box.setObjectName("result")
        self.result_icon = StatusIcon(OK, 32)
        self.result_title = QLabel("")
        rf = self.result_title.font()
        rf.setPointSize(rf.pointSize() + 2)
        rf.setBold(True)
        self.result_title.setFont(rf)
        self.result_text = QLabel("")
        self.result_text.setWordWrap(True)
        rtext = QVBoxLayout()
        rtext.addWidget(self.result_title)
        rtext.addWidget(self.result_text)
        rlay = QHBoxLayout(self.result_box)
        rlay.setContentsMargins(12, 10, 12, 10)
        rlay.setSpacing(12)
        rlay.addWidget(self.result_icon, 0, Qt.AlignTop)
        rlay.addLayout(rtext, 1)
        self.result_box.hide()

        self.cancel_btn = QPushButton(T.BTN_CANCEL)
        self.cancel_btn.clicked.connect(self.request_cancel)
        self.close_btn = QPushButton(T.BTN_CLOSE)
        self.close_btn.setObjectName("primary")
        self.close_btn.clicked.connect(self.accept)
        self.close_btn.hide()
        buttons = QHBoxLayout()
        buttons.addWidget(self.elapsed, 1)
        buttons.addWidget(self.cancel_btn)
        buttons.addWidget(self.close_btn)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(10)
        lay.addWidget(title)
        lay.addWidget(intro)
        lay.addWidget(steps_box)
        lay.addWidget(self.status_line)
        lay.addWidget(self.progress)
        lay.addWidget(self.result_box)
        lay.addLayout(buttons)

        self._ticker = QTimer(self)
        self._ticker.setInterval(100)
        self._ticker.timeout.connect(self._tick)
        self._ticker.start()
        self._fit()

        backend.repair_event.connect(self.on_event)
        backend.backend_error.connect(self.on_backend_error)

    def _fit(self) -> None:
        """Sarılan metinler sığsın diye yüksekliği sabit genişliğe göre hesaplar."""
        lay = self.layout()
        lay.activate()
        height = lay.heightForWidth(self.width()) if lay.hasHeightForWidth() else -1
        self.setFixedHeight(max(height, lay.minimumSize().height()))

    # --- akış -----------------------------------------------------------------
    def begin(self) -> None:
        self.log.write("repair_clicked")
        self.backend.start_repair()

    def _tick(self) -> None:
        ms = int((time.monotonic() - self._started_at) * 1000)
        self.elapsed.setText(T.ELAPSED.format(seconds=fmt_seconds(ms)))

    def on_event(self, event: dict) -> None:
        if self.outcome is not None:
            return
        kind = event.get("type")
        step = event.get("step")
        if kind == c.EV_STARTED:
            self.status_line.setText(T.REPAIR_INTRO)
        elif kind == c.EV_STEP_STARTED and step in self.rows:
            self.rows[step].set_state(RUNNING, T.STEP_STATE_RUNNING)
            self.status_line.setText("%s…" % T.STEP_NAMES[step])
        elif kind == c.EV_STEP_FINISHED and step in self.rows:
            if event.get("result") == c.STEP_RESULT_OK:
                self.rows[step].set_state(OK, T.STEP_STATE_OK)
            elif event.get("result") == c.STEP_RESULT_SKIPPED:
                self.rows[step].set_state(SKIPPED, T.STEP_STATE_SKIPPED)
            else:
                self.rows[step].set_state(FAIL, T.STEP_STATE_FAIL)
        elif kind == c.EV_CONFIRMATION_REQUIRED and step in self.rows:
            self.rows[step].set_state(WAITING, T.STEP_STATE_WAITING)
            self.status_line.setText(T.STEP_STATE_WAITING)
            if self.cancel_box is not None:
                # İki soru üst üste açılmasın: önce "durdurulsun mu?" cevaplansın.
                self._pending_confirm = step
            else:
                self._ask_confirmation(step)
        elif kind == c.EV_ROLLBACK_STARTED:
            self.status_line.setText(T.ROLLBACK_RUNNING)
            self.cancel_btn.setEnabled(False)
        elif kind == c.EV_FINISHED:
            self._finish(event)

    def on_backend_error(self, kind: str, message: str) -> None:
        if self.outcome is not None:
            return
        self.log.write("backend_error", error=kind, message=message, where="repair")
        if kind == ERROR_NOT_AUTHORIZED:
            self._finish({"outcome": c.OUTCOME_NOT_AUTHORIZED})
        elif kind == ERROR_BUSY:
            self.status_line.setText(T.BUSY_TEXT)
        else:
            self._finish({"outcome": c.OUTCOME_ERROR, "message": message})

    # --- onay -----------------------------------------------------------------
    def _ask_confirmation(self, step: str) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(T.CONFIRM_NM_TITLE)
        box.setText("<b>%s</b>" % T.CONFIRM_NM_TITLE)
        box.setInformativeText("%s<br><br>%s" % (T.CONFIRM_NM_TEXT, T.CONFIRM_NM_INFO))
        yes = box.addButton(T.CONFIRM_NM_YES, QMessageBox.AcceptRole)
        no = box.addButton(T.CONFIRM_NM_NO, QMessageBox.RejectRole)
        box.setDefaultButton(no)   # güvenli varsayılan: Enter iptal eder
        box.setEscapeButton(no)
        self.confirm_box = box
        self.log.write("confirmation_shown", step=step)

        def answered(_result: int) -> None:
            self.confirm_box = None
            # Onarım bu arada bittiyse (ör. servisteki onay süresi doldu) pencereyi
            # _finish kapatmıştır; kullanıcı cevap vermedi, servise de bir şey gönderilmez.
            if self.outcome is not None:
                return
            approved = box.clickedButton() is yes
            self.log.write("confirmation_answered", step=step, approved=approved)
            if approved:
                self.rows[step].set_state(RUNNING, T.STEP_STATE_RUNNING)
            self.backend.confirm(approved)

        box.finished.connect(answered)
        box.open()

    # --- iptal ----------------------------------------------------------------
    def request_cancel(self) -> None:
        if self.outcome is not None or self._cancel_requested:
            return
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(T.CONFIRM_CANCEL_TITLE)
        box.setText("<b>%s</b>" % T.CONFIRM_CANCEL_TITLE)
        box.setInformativeText(T.CONFIRM_CANCEL_TEXT)
        yes = box.addButton(T.CONFIRM_CANCEL_YES, QMessageBox.DestructiveRole)
        no = box.addButton(T.CONFIRM_CANCEL_NO, QMessageBox.RejectRole)
        box.setDefaultButton(no)
        box.setEscapeButton(no)
        self.cancel_box = box
        self.log.write("repair_cancel_clicked")

        def answered(_result: int) -> None:
            self.cancel_box = None
            pending, self._pending_confirm = self._pending_confirm, None
            if self.outcome is not None:
                return
            if box.clickedButton() is yes:
                # Bekleyen onay gösterilmez; servis onay beklerken gelen iptali geri almayla bitirir.
                self._cancel_requested = True
                self.cancel_btn.setEnabled(False)
                self.status_line.setText(T.ROLLBACK_RUNNING)
                self.log.write("repair_cancel_confirmed")
                self.backend.cancel_repair()
            elif pending is not None:
                self._ask_confirmation(pending)

        box.finished.connect(answered)
        box.open()

    def reject(self) -> None:  # Esc / pencere kapatma
        if self.outcome is None:
            self.request_cancel()
        else:
            super().reject()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.outcome is None:
            event.ignore()
            self.request_cancel()
        else:
            super().closeEvent(event)

    # --- sonuç ----------------------------------------------------------------
    def _finish(self, event: dict) -> None:
        outcome = event.get("outcome", c.OUTCOME_ERROR)
        final = event.get("final_report")

        # Güvenlik ağı: servis "fixed" dese bile son teşhis sağlıklı değilse
        # kullanıcıya asla "onarıldı" denmez.
        if outcome == c.OUTCOME_FIXED and (not final or final.get("overall") != c.OVERALL_OK):
            self.log.write("contract_violation", detail="fixed but final_report not ok")
            outcome = c.OUTCOME_NOT_FIXED

        self.outcome = outcome
        self.setWindowTitle(T.REPAIR_TITLE_DONE)
        self.title_label.setText(T.REPAIR_TITLE_DONE)
        self._ticker.stop()
        self.elapsed.setText("")
        self.progress.hide()
        self.status_line.hide()
        self.cancel_btn.hide()
        self.close_btn.show()
        self.close_btn.setDefault(True)
        self.close_btn.setFocus()
        if self.confirm_box is not None:
            self.confirm_box.done(0)
        if self.cancel_box is not None:
            self.cancel_box.done(0)

        # Hiç çalışmayan adımları işaretle
        for row in self.rows.values():
            if row.icon.kind() in (PENDING, WAITING, RUNNING):
                if outcome == c.OUTCOME_FIXED:
                    row.set_state(SKIPPED, T.STEP_STATE_NOT_NEEDED)
                else:
                    row.set_state(SKIPPED, T.STEP_STATE_SKIPPED)

        duration = int(event.get("duration_ms") or (time.monotonic() - self._started_at) * 1000)
        fixing_step = ""
        for item in event.get("steps", []):
            if item.get("result") == c.STEP_RESULT_OK:
                fixing_step = T.STEP_NAMES.get(item.get("step"), item.get("step", ""))
        fault = ""
        if final and final.get("failed_layer"):
            fault = T.FAULT_TITLES.get(final["failed_layer"], final["failed_layer"])

        self.result_icon.set_kind(RESULT_ICON.get(outcome, FAIL))
        self.result_title.setText(T.RESULT_TITLES.get(outcome, T.RESULT_TITLES[c.OUTCOME_ERROR]))
        self.result_text.setText(T.RESULT_TEXTS.get(outcome, T.RESULT_TEXTS[c.OUTCOME_ERROR]).format(
            seconds=fmt_seconds(duration), step=fixing_step or "—",
            fault=fault or "ağa erişilemiyor", message=event.get("message", ""),
        ))
        self.result_box.setProperty("outcome", "ok" if outcome == c.OUTCOME_FIXED else "bad")
        self.result_box.style().unpolish(self.result_box)
        self.result_box.style().polish(self.result_box)
        self.result_box.show()
        self._fit()
        QTimer.singleShot(0, self._fit)

        self.log.write("repair_result_shown", outcome=outcome, duration_ms=duration)
        self.repair_finished.emit(outcome)
