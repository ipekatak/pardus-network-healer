"""Gerçek servise D-Bus üzerinden bağlanan istemci.

python3-dbus yerine PyQt5'in kendi QtDBus modülü kullanılır: Qt olay
döngüsüyle doğrudan çalışır, ek ana döngü (GLib) entegrasyonu gerekmez.
Tüm çağrılar asenkrondur; arayüz hiçbir zaman servis yanıtını beklerken donmaz.

Pardus'ta gereken paket: python3-pyqt5 (QtDBus bunun içindedir).
"""

from __future__ import annotations

from typing import Callable, Optional

from PyQt5.QtCore import pyqtSlot
from PyQt5.QtDBus import (
    QDBusConnection,
    QDBusMessage,
    QDBusPendingCallWatcher,
    QDBusPendingReply,
    QDBusServiceWatcher,
)

from network_healer.common import contract as c

from .base import (
    Backend,
    ERROR_OTHER,
    ERROR_PROTOCOL,
    ERROR_SERVICE_UNAVAILABLE,
    error_kind_from_dbus_name,
)

# Teşhis en fazla birkaç saniye sürer. Onarım çağrıları ise polkit parola
# penceresini bekleyebilir; kullanıcı parolayı yazarken zaman aşımı olmasın.
TIMEOUTS_MS = {
    "Diagnose": 15000,
    "GetLastReport": 5000,
    "StartRepair": 120000,
    "Confirm": 120000,
    "CancelRepair": 10000,
}


class DBusBackend(Backend):
    name = "dbus"

    def __init__(self, session_bus: bool = False, parent=None) -> None:
        super().__init__(parent)
        self._bus = QDBusConnection.sessionBus() if session_bus else QDBusConnection.systemBus()
        self._repair_id: Optional[str] = None
        self._watchers = set()
        self._started = False
        self._service_watcher: Optional[QDBusServiceWatcher] = None

    # --- bağlantı ---------------------------------------------------------------
    def start(self) -> None:
        if not self._bus.isConnected():
            self.availability_changed.emit(False)
            self.backend_error.emit(ERROR_SERVICE_UNAVAILABLE,
                                    "D-Bus'a bağlanılamadı: %s" % self._bus.lastError().message())
            return

        self._started = True
        self._bus.connect(c.BUS_NAME, c.OBJECT_PATH, c.INTERFACE, "StatusChanged",
                          self._on_status_changed)
        self._bus.connect(c.BUS_NAME, c.OBJECT_PATH, c.INTERFACE, "RepairEvent",
                          self._on_repair_event)

        self._service_watcher = QDBusServiceWatcher(
            c.BUS_NAME, self._bus,
            QDBusServiceWatcher.WatchForRegistration | QDBusServiceWatcher.WatchForUnregistration,
            self,
        )
        self._service_watcher.serviceRegistered.connect(self._on_registered)
        self._service_watcher.serviceUnregistered.connect(self._on_unregistered)

        registered = self._bus.interface().isServiceRegistered(c.BUS_NAME).value()
        self.availability_changed.emit(bool(registered))
        if registered:
            self.diagnose()
        else:
            self.backend_error.emit(ERROR_SERVICE_UNAVAILABLE, "Servis çalışmıyor")

    def _on_registered(self, _name: str) -> None:
        self.availability_changed.emit(True)
        self.diagnose()

    def _on_unregistered(self, _name: str) -> None:
        self._repair_id = None
        self.availability_changed.emit(False)
        self.backend_error.emit(ERROR_SERVICE_UNAVAILABLE, "Servis durdu")

    # --- yardımcılar ------------------------------------------------------------
    def _call(self, method: str, *args, on_ok: Optional[Callable] = None) -> None:
        if not self._started:
            self.backend_error.emit(ERROR_SERVICE_UNAVAILABLE, "Servise bağlanılmadı")
            return
        msg = QDBusMessage.createMethodCall(c.BUS_NAME, c.OBJECT_PATH, c.INTERFACE, method)
        if args:
            msg.setArguments(list(args))
        pending = self._bus.asyncCall(msg, TIMEOUTS_MS.get(method, 15000))
        watcher = QDBusPendingCallWatcher(pending, self)
        self._watchers.add(watcher)

        def finished(w: QDBusPendingCallWatcher) -> None:
            # PyQt5'te slot içinden kaçan istisna uygulamayı kapatır (abort);
            # servis tuhaf bir yanıt verse bile arayüz ayakta kalmalı.
            try:
                self._watchers.discard(w)
                reply = QDBusPendingReply(w)
                if reply.isError():
                    err = reply.error()
                    self.backend_error.emit(error_kind_from_dbus_name(err.name()),
                                            "%s: %s" % (method, err.message()))
                elif on_ok is not None:
                    args = reply.reply().arguments()
                    on_ok(args[0] if args else None)
            except Exception as exc:  # noqa: BLE001
                self.backend_error.emit(ERROR_PROTOCOL, "%s yanıtı işlenemedi: %s" % (method, exc))
            finally:
                w.deleteLater()

        watcher.finished.connect(finished)

    def _emit_report(self, text: str) -> None:
        if not text:
            return
        try:
            report = c.DiagnosisReport.from_json(text)
        except c.ContractError as exc:
            self.backend_error.emit(ERROR_PROTOCOL, str(exc))
            return
        self.status_changed.emit(report)

    # --- sinyaller --------------------------------------------------------------
    @pyqtSlot(str)
    def _on_status_changed(self, report_json: str) -> None:
        self._emit_report(report_json)

    @pyqtSlot(str, str)
    def _on_repair_event(self, repair_id: str, event_json: str) -> None:
        # Başka bir istemcinin başlattığı onarımı da gösterebiliriz; şimdilik
        # yalnızca bizim başlattığımızı (ya da henüz id'si gelmemiş olanı) izle.
        if self._repair_id is not None and repair_id != self._repair_id:
            return
        try:
            event = c.parse_event(event_json)
        except c.ContractError as exc:
            self.backend_error.emit(ERROR_PROTOCOL, str(exc))
            return
        if self._repair_id is None and event["type"] == c.EV_STARTED:
            self._repair_id = repair_id
        if event["type"] == c.EV_FINISHED:
            self._repair_id = None
        self.repair_event.emit(event)

    # --- Backend arayüzü --------------------------------------------------------
    def diagnose(self) -> None:
        # Rapor ayrıca StatusChanged ile de gelir; burada yanıtı da işliyoruz ki
        # sinyal kaçsa bile ekran güncellensin.
        self._call("Diagnose", on_ok=lambda value: self._emit_report(value or ""))

    def start_repair(self) -> None:
        def ok(repair_id) -> None:
            if repair_id:
                self._repair_id = str(repair_id)

        self._call("StartRepair", on_ok=ok)

    def confirm(self, approved: bool) -> None:
        if self._repair_id is None:
            self.backend_error.emit(ERROR_OTHER, "Onay verilecek onarım yok")
            return
        self._call("Confirm", self._repair_id, bool(approved))

    def cancel_repair(self) -> None:
        if self._repair_id is None:
            return
        self._call("CancelRepair", self._repair_id)
