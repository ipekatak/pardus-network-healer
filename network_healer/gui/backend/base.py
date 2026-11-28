"""Arayüzün servisle konuştuğu soyut katman.

Arayüz yalnızca bu sınıfın sinyallerini ve metotlarını bilir. Altında
MockBackend (sahte servis) ya da DBusBackend (gerçek servis) çalışır.
"""

from __future__ import annotations

from PyQt5.QtCore import QObject, pyqtSignal

from network_healer.common import contract as c

# backend_error sinyalindeki hata türleri
ERROR_SERVICE_UNAVAILABLE = "service_unavailable"
ERROR_NOT_AUTHORIZED = "not_authorized"
ERROR_BUSY = "busy"
ERROR_PROTOCOL = "protocol"     # sözleşmeye uymayan veri
ERROR_OTHER = "other"

_DBUS_TO_KIND = {
    c.ERR_NOT_AUTHORIZED: ERROR_NOT_AUTHORIZED,
    c.ERR_BUSY: ERROR_BUSY,
    "org.freedesktop.DBus.Error.ServiceUnknown": ERROR_SERVICE_UNAVAILABLE,
    "org.freedesktop.DBus.Error.NameHasNoOwner": ERROR_SERVICE_UNAVAILABLE,
    "org.freedesktop.DBus.Error.NoReply": ERROR_SERVICE_UNAVAILABLE,
    "org.freedesktop.DBus.Error.Timeout": ERROR_SERVICE_UNAVAILABLE,
    "org.freedesktop.DBus.Error.AccessDenied": ERROR_NOT_AUTHORIZED,
}


def error_kind_from_dbus_name(name: str) -> str:
    return _DBUS_TO_KIND.get(name, ERROR_OTHER)


class Backend(QObject):
    #: DiagnosisReport — her teşhisten sonra
    status_changed = pyqtSignal(object)
    #: dict — RepairEvent (docs/CONTRACT.md §3)
    repair_event = pyqtSignal(object)
    #: (tür, mesaj) — ERROR_* sabitlerinden biri
    backend_error = pyqtSignal(str, str)
    #: servis ulaşılabilir mi
    availability_changed = pyqtSignal(bool)

    name = "base"

    def start(self) -> None:
        """Bağlantıyı kurar, ilk teşhisi ister."""

    def diagnose(self) -> None:
        raise NotImplementedError

    def start_repair(self) -> None:
        """Başarılıysa repair_event('started') gelir; değilse backend_error."""
        raise NotImplementedError

    def confirm(self, approved: bool) -> None:
        raise NotImplementedError

    def cancel_repair(self) -> None:
        raise NotImplementedError
