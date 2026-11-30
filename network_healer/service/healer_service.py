"""D-Bus + polkit tabanlı gerçek Network Healer arka plan servisi."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Dict, Optional

import dbus
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib

from network_healer.common import contract as c
from network_healer.common.eventlog import EventLog
from network_healer.diagnosis import run_diagnosis
from network_healer.service.repair_engine import RepairEngine

SERVICE_LOG_PATH = Path("/var/log/network-healer/service.jsonl")


class PolkitAuthorizer:
    """System bus üzerinde çağrıyı yapan D-Bus istemcisinin polkit yetkisini doğrular."""

    def __init__(self, bus: dbus.Bus, enforce: bool = True) -> None:
        self._bus = bus
        self._enforce = enforce

    def check(self, sender: str, action_id: str, allow_user_interaction: bool = True) -> bool:
        if not self._enforce:
            return True
        try:
            proxy = self._bus.get_object(
                "org.freedesktop.PolicyKit1", "/org/freedesktop/PolicyKit1/Authority"
            )
            authority = dbus.Interface(proxy, "org.freedesktop.PolicyKit1.Authority")
            subject = ("system-bus-name", {"name": dbus.String(sender)})
            details: Dict[str, str] = {}
            flags = dbus.UInt32(1 if allow_user_interaction else 0)
            is_authorized, _is_challenge, _details = authority.CheckAuthorization(
                subject, action_id, details, flags, ""
            )
            return bool(is_authorized)
        except dbus.DBusException:
            return False


class NetworkHealerDBusService(dbus.service.Object):
    def __init__(self, bus: dbus.Bus, enforce_polkit: bool = True, poll_interval_ms: int = 2000) -> None:
        bus_name = dbus.service.BusName(c.BUS_NAME, bus=bus)
        super().__init__(bus_name, c.OBJECT_PATH)
        self._log = EventLog("service", SERVICE_LOG_PATH)
        self._auth = PolkitAuthorizer(bus, enforce=enforce_polkit)
        self._last_report: Optional[c.DiagnosisReport] = None
        self._diag_lock = threading.Lock()
        self._diag_running = False
        self._engine = RepairEngine(
            on_event=self._emit_repair_event,
            on_status=self._handle_status_update,
            event_log=self._log,
        )
        GLib.timeout_add(poll_interval_ms, self._periodic_tick)

    def _run_diagnosis_async(self) -> None:
        def _worker() -> None:
            try:
                report = run_diagnosis()
                GLib.idle_add(self._apply_status_update_on_main, report)
            finally:
                with self._diag_lock:
                    self._diag_running = False

        with self._diag_lock:
            if self._diag_running:
                return
            self._diag_running = True

        threading.Thread(target=_worker, daemon=True).start()

    def _periodic_tick(self) -> bool:
        if not self._engine.busy:
            self._run_diagnosis_async()
        return True

    def _apply_status_update_on_main(self, report: c.DiagnosisReport) -> bool:
        self._last_report = report
        self.StatusChanged(report.to_json())
        return False

    def _handle_status_update(self, report: c.DiagnosisReport) -> None:
        GLib.idle_add(self._apply_status_update_on_main, report)

    def _emit_repair_event_on_main(self, repair_id: str, event_json: str) -> bool:
        self.RepairEvent(repair_id, event_json)
        return False

    def _emit_repair_event(self, repair_id: str, payload: Dict[str, Any]) -> None:
        event_json = json.dumps(payload, ensure_ascii=False)
        GLib.idle_add(self._emit_repair_event_on_main, repair_id, event_json)

    @dbus.service.method(c.INTERFACE, in_signature="", out_signature="s")
    def Diagnose(self) -> str:
        report = run_diagnosis()
        self._handle_status_update(report)
        return report.to_json()

    @dbus.service.method(c.INTERFACE, in_signature="", out_signature="s")
    def GetLastReport(self) -> str:
        return self._last_report.to_json() if self._last_report else ""

    @dbus.service.method(c.INTERFACE, in_signature="", out_signature="s", sender_keyword="sender")
    def StartRepair(self, sender: str = "") -> str:
        if not self._auth.check(sender, c.POLKIT_ACTION_REPAIR, allow_user_interaction=True):
            self._log.write("auth_denied", action=c.POLKIT_ACTION_REPAIR)
            raise dbus.DBusException("polkit: onarım yetkisi reddedildi", name=c.ERR_NOT_AUTHORIZED)
        try:
            return self._engine.start()
        except RuntimeError as exc:
            raise dbus.DBusException("Zaten bir onarım sürüyor", name=c.ERR_BUSY) from exc

    @dbus.service.method(c.INTERFACE, in_signature="sb", out_signature="", sender_keyword="sender")
    def Confirm(self, repair_id: str, approved: bool, sender: str = "") -> None:
        if approved:
            if not self._auth.check(sender, c.POLKIT_ACTION_RESTART_NM, allow_user_interaction=True):
                self._log.write("auth_denied", action=c.POLKIT_ACTION_RESTART_NM)
                self._engine.confirm(repair_id, False)
                raise dbus.DBusException(
                    "polkit: NetworkManager yeniden başlatma yetkisi reddedildi",
                    name=c.ERR_NOT_AUTHORIZED,
                )
        try:
            self._engine.confirm(repair_id, bool(approved))
        except KeyError as exc:
            raise dbus.DBusException(f"Bilinmeyen onarım: {repair_id}", name=c.ERR_UNKNOWN_REPAIR) from exc

    @dbus.service.method(c.INTERFACE, in_signature="s", out_signature="")
    def CancelRepair(self, repair_id: str) -> None:
        try:
            self._engine.cancel(repair_id)
        except KeyError as exc:
            raise dbus.DBusException(f"Bilinmeyen onarım: {repair_id}", name=c.ERR_UNKNOWN_REPAIR) from exc

    @dbus.service.signal(c.INTERFACE, signature="s")
    def StatusChanged(self, report_json: str) -> None:
        pass

    @dbus.service.signal(c.INTERFACE, signature="ss")
    def RepairEvent(self, repair_id: str, event_json: str) -> None:
        pass