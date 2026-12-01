"""Arayüzün içinde çalışan sahte servis (D-Bus gerekmez; Mac'te de çalışır)."""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QTimer

from network_healer.common import contract as c
from network_healer.mock.engine import MockEngine, MockError

from .base import Backend, ERROR_SERVICE_UNAVAILABLE, error_kind_from_dbus_name


class MockBackend(Backend):
    name = "mock"

    def __init__(self, scenario: str = "healthy", step_ms: int = 900, diag_ms: int = 400,
                 poll_ms: int = 2000, confirm_timeout_ms: int = 60_000, parent=None) -> None:
        super().__init__(parent)
        self._repair_id: Optional[str] = None
        self.engine = MockEngine(
            schedule=self._schedule,
            on_status=self.status_changed.emit,
            on_event=self._on_event,
            scenario=scenario,
            step_ms=step_ms,
            diag_ms=diag_ms,
            confirm_timeout_ms=confirm_timeout_ms,
        )
        self._poll = QTimer(self)
        self._poll.setInterval(poll_ms)
        self._poll.timeout.connect(self.engine.tick)

    def _schedule(self, delay_ms: int, fn) -> None:
        QTimer.singleShot(delay_ms, fn)

    def _on_event(self, repair_id: str, event: dict) -> None:
        if event.get("type") == c.EV_FINISHED:
            self._repair_id = None
        self.repair_event.emit(event)

    def _fail(self, exc: MockError) -> None:
        self.backend_error.emit(error_kind_from_dbus_name(exc.name), exc.message)

    # --- Backend arayüzü ------------------------------------------------------
    def start(self) -> None:
        self.availability_changed.emit(self.engine.available)
        if self.engine.available:
            self._poll.start()
            self.diagnose()
        else:
            self.backend_error.emit(ERROR_SERVICE_UNAVAILABLE, "Servis çalışmıyor (mock)")

    def set_scenario(self, name: str) -> None:
        """Hata enjeksiyonu yerine: senaryoyu değiştirir."""
        was_available = self.engine.available
        self._repair_id = None
        self.engine.set_scenario(name)
        if self.engine.available != was_available:
            self.availability_changed.emit(self.engine.available)
        if self.engine.available:
            self._poll.start()
        else:
            self._poll.stop()
            self.backend_error.emit(ERROR_SERVICE_UNAVAILABLE, "Servis çalışmıyor (mock)")

    def diagnose(self) -> None:
        try:
            self.engine.diagnose(lambda report: None)
        except MockError as exc:
            self._fail(exc)

    def start_repair(self) -> None:
        try:
            self._repair_id = self.engine.start_repair()
        except MockError as exc:
            self._fail(exc)

    def confirm(self, approved: bool) -> None:
        if self._repair_id is None:
            return
        try:
            self.engine.confirm(self._repair_id, approved)
        except MockError as exc:
            self._fail(exc)

    def cancel_repair(self) -> None:
        if self._repair_id is None:
            return
        try:
            self.engine.cancel(self._repair_id)
        except MockError as exc:
            self._fail(exc)
