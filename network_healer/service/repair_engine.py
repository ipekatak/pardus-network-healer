"""Karar tablosuna göre adım adım ağ onarım motoru."""

from __future__ import annotations

import subprocess
import threading
import time
from dataclasses import asdict
from typing import Any, Callable, Dict, List, Optional

from network_healer.common import contract as c
from network_healer.common.eventlog import EventLog, now_iso
from network_healer.diagnosis import run_diagnosis
from network_healer.service.backup_manager import BackupManager

LAYER_RANK = {
    c.LAYER_LINK: 0,
    c.LAYER_IP: 1,
    c.LAYER_GATEWAY: 2,
    c.LAYER_DNS: 3,
    c.LAYER_INTERNET: 4,
}


def _is_worse(initial: c.DiagnosisReport, current: c.DiagnosisReport) -> bool:
    if initial.overall == c.OVERALL_OK and current.overall == c.OVERALL_FAULT:
        return True
    if initial.failed_layer and current.failed_layer:
        return LAYER_RANK[current.failed_layer] < LAYER_RANK[initial.failed_layer]
    return False


class RepairEngine:
    def __init__(
        self,
        on_event: Callable[[str, Dict[str, Any]], None],
        on_status: Callable[[c.DiagnosisReport], None],
        event_log: Optional[EventLog] = None,
        backup_manager: Optional[BackupManager] = None,
        diagnose_fn: Callable[[], c.DiagnosisReport] = run_diagnosis,
        confirm_timeout_sec: float = 60.0,
    ) -> None:
        self._on_event = on_event
        self._on_status = on_status
        self._log = event_log or EventLog("service")
        self._backup = backup_manager or BackupManager()
        self._diagnose = diagnose_fn
        self._confirm_timeout = confirm_timeout_sec

        self._lock = threading.Lock()
        self._counter = 0
        self._active_id: Optional[str] = None
        self._cancel_event = threading.Event()
        self._confirm_event = threading.Event()
        self._confirm_approved: Optional[bool] = None

    @property
    def busy(self) -> bool:
        with self._lock:
            return self._active_id is not None

    def start(self) -> str:
        with self._lock:
            if self._active_id is not None:
                raise RuntimeError(c.ERR_BUSY)
            self._counter += 1
            repair_id = f"r{self._counter}"
            self._active_id = repair_id
            self._cancel_event.clear()
            self._confirm_event.clear()
            self._confirm_approved = None

        thread = threading.Thread(target=self._run, args=(repair_id,), daemon=True)
        thread.start()
        return repair_id

    def confirm(self, repair_id: str, approved: bool) -> None:
        with self._lock:
            if self._active_id != repair_id:
                raise KeyError(c.ERR_UNKNOWN_REPAIR)
            self._confirm_approved = approved
            self._confirm_event.set()

    def cancel(self, repair_id: str) -> None:
        with self._lock:
            if self._active_id != repair_id:
                raise KeyError(c.ERR_UNKNOWN_REPAIR)
            self._cancel_event.set()
            self._confirm_event.set()

    def _emit(self, repair_id: str, payload: Dict[str, Any]) -> None:
        data = dict(payload)
        data.setdefault("ts", now_iso())
        self._log.write(f"repair_{data['type']}", repair_id=repair_id, **{k: v for k, v in data.items() if k != "type"})
        self._on_event(repair_id, data)

    def _run_cmd(self, args: List[str]) -> tuple[bool, str]:
        res = subprocess.run(args, capture_output=True, text=True, check=False)
        if res.returncode == 0:
            return True, res.stdout.strip()
        return False, res.stderr.strip() or f"Komut hata kodu: {res.returncode}"

    def _execute_step(self, step: str, conn_uuid: Optional[str]) -> tuple[bool, str]:
        if step == c.STEP_DNS_RELOAD:
            return self._run_cmd(["nmcli", "general", "reload", "dns-rc"])

        if step == c.STEP_REACTIVATE:
            if not conn_uuid:
                active = self._backup.get_active_connection()
                conn_uuid = active["uuid"]
            if not conn_uuid:
                return False, "Etkin bağlantı profili bulunamadı"
            self._run_cmd(["nmcli", "connection", "down", conn_uuid])
            ok, msg = self._run_cmd(["nmcli", "connection", "up", conn_uuid])
            time.sleep(1.0)
            return ok, msg

        if step == c.STEP_NM_RESTART:
            ok, msg = self._run_cmd(["systemctl", "restart", "NetworkManager"])
            time.sleep(2.5)
            return ok, msg

        return False, f"Bilinmeyen adım: {step}"

    def _run(self, repair_id: str) -> None:
        started_mono = time.monotonic()
        steps_history: List[Dict[str, Any]] = []
        snap = self._backup.capture()
        initial_report = self._diagnose()
        self._emit(repair_id, {"type": c.EV_STARTED, "initial_report": asdict(initial_report)})

        if initial_report.overall == c.OVERALL_OK:
            self._finish(repair_id, c.OUTCOME_FIXED, started_mono, steps_history, initial_report, "Ağ zaten sağlıklı")
            return

        for step in c.REPAIR_STEPS:
            if self._cancel_event.is_set():
                self._handle_rollback(repair_id, "cancelled", started_mono, steps_history)
                return

            if step in c.STEPS_REQUIRING_CONFIRMATION:
                self._confirm_event.clear()
                self._confirm_approved = None
                self._emit(repair_id, {"type": c.EV_CONFIRMATION_REQUIRED, "step": step})
                got_response = self._confirm_event.wait(timeout=self._confirm_timeout)

                if self._cancel_event.is_set():
                    self._handle_rollback(repair_id, "cancelled", started_mono, steps_history)
                    return

                if not got_response or not self._confirm_approved:
                    steps_history.append({"step": step, "result": c.STEP_RESULT_SKIPPED, "duration_ms": 0})
                    latest = self._diagnose()
                    self._finish(
                        repair_id,
                        c.OUTCOME_DECLINED,
                        started_mono,
                        steps_history,
                        latest,
                        "Kullanıcı son çare adımını onaylamadı",
                    )
                    return

            t0 = time.monotonic()
            self._emit(repair_id, {"type": c.EV_STEP_STARTED, "step": step})
            cmd_ok, cmd_msg = self._execute_step(step, snap.connection_uuid)
            report_after = self._diagnose()
            step_ms = int((time.monotonic() - t0) * 1000)

            if report_after.overall == c.OVERALL_OK:
                steps_history.append({"step": step, "result": c.STEP_RESULT_OK, "duration_ms": step_ms})
                self._emit(
                    repair_id,
                    {
                        "type": c.EV_STEP_FINISHED,
                        "step": step,
                        "result": c.STEP_RESULT_OK,
                        "duration_ms": step_ms,
                        "message": "Sorun çözüldü",
                        "report": asdict(report_after),
                    },
                )
                self._finish(repair_id, c.OUTCOME_FIXED, started_mono, steps_history, report_after, "")
                return

            fail_msg = cmd_msg if not cmd_ok else "Adım uygulandı ancak sorun sürüyor"
            steps_history.append({"step": step, "result": c.STEP_RESULT_FAIL, "duration_ms": step_ms})
            self._emit(
                repair_id,
                {
                    "type": c.EV_STEP_FINISHED,
                    "step": step,
                    "result": c.STEP_RESULT_FAIL,
                    "duration_ms": step_ms,
                    "message": fail_msg,
                    "report": asdict(report_after),
                },
            )

            if _is_worse(initial_report, report_after):
                self._handle_rollback(repair_id, "worse", started_mono, steps_history)
                return

        final_report = self._diagnose()
        outcome = c.OUTCOME_FIXED if final_report.overall == c.OVERALL_OK else c.OUTCOME_NOT_FIXED
        msg = "" if outcome == c.OUTCOME_FIXED else "Tüm adımlar denendi, sorun sürüyor"
        self._finish(repair_id, outcome, started_mono, steps_history, final_report, msg)

    def _handle_rollback(
        self,
        repair_id: str,
        reason: str,
        started_mono: float,
        steps_history: List[Dict[str, Any]],
    ) -> None:
        self._emit(repair_id, {"type": c.EV_ROLLBACK_STARTED, "reason": reason})
        _, restore_msg = self._backup.restore()
        final_report = self._diagnose()
        outcome = c.OUTCOME_CANCELLED if reason == "cancelled" else c.OUTCOME_ROLLED_BACK
        self._finish(repair_id, outcome, started_mono, steps_history, final_report, restore_msg)

    def _finish(
        self,
        repair_id: str,
        outcome: str,
        started_mono: float,
        steps_history: List[Dict[str, Any]],
        final_report: c.DiagnosisReport,
        message: str,
    ) -> None:
        if outcome == c.OUTCOME_FIXED and final_report.overall != c.OVERALL_OK:
            outcome = c.OUTCOME_NOT_FIXED
        duration_ms = int((time.monotonic() - started_mono) * 1000)
        self._emit(
            repair_id,
            {
                "type": c.EV_FINISHED,
                "outcome": outcome,
                "duration_ms": duration_ms,
                "steps": steps_history,
                "final_report": asdict(final_report),
                "message": message,
            },
        )
        with self._lock:
            self._active_id = None
        self._on_status(final_report)