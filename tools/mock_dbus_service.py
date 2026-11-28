#!/usr/bin/env python3
"""docs/CONTRACT.md'deki D-Bus arayüzünü sahte verilerle sunan servis.

Amaç:
  * Arayüzün gerçek D-Bus yolunu (DBusBackend) servis hazır olmadan sınamak.
  * Tenay için gerçek servisin iskeleti: metot/sinyal imzaları aynı kalmalı.

Pardus VM'de (session bus, root gerekmez):
    python3 tools/mock_dbus_service.py --scenario dns
    python3 -m network_healer.gui --session        # başka bir terminalde

Gerekenler: python3-dbus, python3-gi (Pardus'ta kurulu gelir).
Senaryoyu çalışırken değiştirmek için (hata enjeksiyonu yerine):
    gdbus call --session -d tr.edu.etu.NetworkHealer1 -o /tr/edu/etu/NetworkHealer1 \
        -m tr.edu.etu.NetworkHealer1.Debug.SetScenario gateway
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import dbus  # noqa: E402
import dbus.service  # noqa: E402
from dbus.mainloop.glib import DBusGMainLoop  # noqa: E402
from gi.repository import GLib  # noqa: E402

from network_healer.common import contract as c  # noqa: E402
from network_healer.mock.engine import SCENARIOS, MockEngine, MockError  # noqa: E402

DEBUG_IFACE = c.INTERFACE + ".Debug"


def dbus_error(exc: MockError) -> dbus.DBusException:
    return dbus.DBusException(exc.message, name=exc.name)


class HealerService(dbus.service.Object):
    def __init__(self, bus, scenario: str, step_ms: int, poll_ms: int) -> None:
        super().__init__(dbus.service.BusName(c.BUS_NAME, bus), c.OBJECT_PATH)
        self.engine = MockEngine(
            schedule=lambda ms, fn: GLib.timeout_add(ms, lambda: (fn(), False)[1]),
            on_status=lambda report: self.StatusChanged(report.to_json()),
            on_event=lambda rid, ev: self.RepairEvent(rid, json.dumps(ev, ensure_ascii=False)),
            scenario=scenario,
            step_ms=step_ms,
        )
        GLib.timeout_add(poll_ms, lambda: (self.engine.tick(), True)[1])
        print("Servis hazır: %s (senaryo: %s)" % (c.BUS_NAME, scenario), flush=True)

    # --- metotlar -------------------------------------------------------------
    @dbus.service.method(c.INTERFACE, in_signature="", out_signature="s",
                         async_callbacks=("ok", "err"))
    def Diagnose(self, ok, err):  # noqa: N802
        try:
            self.engine.diagnose(lambda report: ok(report.to_json()))
        except MockError as exc:
            err(dbus_error(exc))

    @dbus.service.method(c.INTERFACE, in_signature="", out_signature="s")
    def GetLastReport(self):  # noqa: N802
        report = self.engine.last_report
        return report.to_json() if report else ""

    @dbus.service.method(c.INTERFACE, in_signature="", out_signature="s")
    def StartRepair(self):  # noqa: N802
        # Gerçek serviste: burada polkit CheckAuthorization(POLKIT_ACTION_REPAIR)
        try:
            return self.engine.start_repair()
        except MockError as exc:
            raise dbus_error(exc)

    @dbus.service.method(c.INTERFACE, in_signature="sb", out_signature="")
    def Confirm(self, repair_id, approved):  # noqa: N802
        # Gerçek serviste: onaylandıysa polkit CheckAuthorization(POLKIT_ACTION_RESTART_NM)
        try:
            self.engine.confirm(str(repair_id), bool(approved))
        except MockError as exc:
            raise dbus_error(exc)

    @dbus.service.method(c.INTERFACE, in_signature="s", out_signature="")
    def CancelRepair(self, repair_id):  # noqa: N802
        try:
            self.engine.cancel(str(repair_id))
        except MockError as exc:
            raise dbus_error(exc)

    # --- sinyaller -------------------------------------------------------------
    @dbus.service.signal(c.INTERFACE, signature="s")
    def StatusChanged(self, report_json):  # noqa: N802
        pass

    @dbus.service.signal(c.INTERFACE, signature="ss")
    def RepairEvent(self, repair_id, event_json):  # noqa: N802
        pass

    # --- yalnızca mock: senaryo değiştirme --------------------------------------
    @dbus.service.method(DEBUG_IFACE, in_signature="s", out_signature="")
    def SetScenario(self, name):  # noqa: N802
        if str(name) not in SCENARIOS or not SCENARIOS[str(name)].available:
            raise dbus.DBusException("Bilinmeyen senaryo: %s" % name,
                                     name=c.INTERFACE + ".Error.InvalidArgs")
        self.engine.set_scenario(str(name))
        print("Senaryo: %s" % name, flush=True)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--system", action="store_true",
                   help="System bus kullan (root ve D-Bus politika dosyası gerekir).")
    p.add_argument("--scenario", default="healthy",
                   choices=sorted(k for k, v in SCENARIOS.items() if v.available))
    p.add_argument("--step-ms", type=int, default=900)
    p.add_argument("--poll-ms", type=int, default=2000)
    args = p.parse_args()

    DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus() if args.system else dbus.SessionBus()
    _service = HealerService(bus, args.scenario, args.step_ms, args.poll_ms)  # noqa: F841
    loop = GLib.MainLoop()
    try:
        loop.run()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
