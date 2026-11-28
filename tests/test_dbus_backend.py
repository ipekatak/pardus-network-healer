"""Gerçek D-Bus yolunu uçtan uca sınar: tools/mock_dbus_service.py + DBusBackend.

python3-dbus / python3-gi ya da dbus-daemon yoksa atlanır (ör. Mac'te).
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from network_healer.common import contract as c

from .conftest import wait_until

ROOT = Path(__file__).resolve().parents[1]


def _has_service_deps() -> bool:
    if shutil.which("dbus-daemon") is None:
        return False
    code = "import dbus, dbus.mainloop.glib, gi.repository.GLib"
    return subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0


pytestmark = pytest.mark.skipif(not _has_service_deps(),
                                reason="python3-dbus/python3-gi/dbus-daemon yok")


@pytest.fixture(scope="module")
def session_bus():
    # QtDBus session bağlantısını süreç boyunca önbelleğe alır; bu yüzden
    # tüm testler tek bir dbus-daemon paylaşır.
    proc = subprocess.Popen(["dbus-daemon", "--session", "--print-address", "--nofork"],
                            stdout=subprocess.PIPE, text=True)
    address = proc.stdout.readline().strip()
    old = os.environ.get("DBUS_SESSION_BUS_ADDRESS")
    os.environ["DBUS_SESSION_BUS_ADDRESS"] = address
    yield address
    proc.terminate()
    if old is None:
        os.environ.pop("DBUS_SESSION_BUS_ADDRESS", None)
    else:
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = old


def start_service(scenario):
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "tools" / "mock_dbus_service.py"),
         "--scenario", scenario, "--step-ms", "20", "--poll-ms", "60000"],
        stdout=subprocess.PIPE, text=True)
    assert "hazır" in proc.stdout.readline()
    time.sleep(0.1)
    return proc


def test_dbus_end_to_end(qapp, session_bus):
    # QDBusConnection.sessionBus() ilk kullanımda adresi ortam değişkeninden okur
    from network_healer.gui.backend.dbus_client import DBusBackend

    proc = start_service("gateway")
    try:
        backend = DBusBackend(session_bus=True)
        reports, events, errors = [], [], []
        backend.status_changed.connect(reports.append)
        backend.repair_event.connect(events.append)
        backend.backend_error.connect(lambda k, m: errors.append((k, m)))
        backend.start()
        wait_until(lambda: reports)
        assert reports[-1].failed_layer == c.LAYER_GATEWAY

        backend.start_repair()
        wait_until(lambda: any(e["type"] == c.EV_CONFIRMATION_REQUIRED for e in events))
        backend.confirm(True)
        wait_until(lambda: any(e["type"] == c.EV_FINISHED for e in events))
        assert events[-1]["outcome"] == c.OUTCOME_FIXED
        assert not errors

    finally:
        proc.terminate()
        proc.wait()


def test_dbus_not_authorized_maps_to_error(qapp, session_bus):
    from network_healer.gui.backend.base import ERROR_NOT_AUTHORIZED
    from network_healer.gui.backend.dbus_client import DBusBackend

    proc = start_service("not_authorized")
    try:
        backend = DBusBackend(session_bus=True)
        reports, errors = [], []
        backend.status_changed.connect(reports.append)
        backend.backend_error.connect(lambda k, m: errors.append(k))
        backend.start()
        wait_until(lambda: reports)
        backend.start_repair()
        wait_until(lambda: errors)
        assert errors == [ERROR_NOT_AUTHORIZED]
    finally:
        proc.terminate()
        proc.wait()
