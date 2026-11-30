"""python3 -m network_healer.service [--session]"""

from __future__ import annotations

import argparse
import dbus
import dbus.mainloop.glib
from gi.repository import GLib

from network_healer.service.healer_service import NetworkHealerDBusService


def main() -> None:
    parser = argparse.ArgumentParser(description="Pardus Network Healer D-Bus Servisi")
    parser.add_argument("--session", action="store_true", help="Geliştirme için session bus kullan")
    args = parser.parse_args()

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus() if args.session else dbus.SystemBus()
    _service = NetworkHealerDBusService(bus=bus, enforce_polkit=not args.session)

    loop = GLib.MainLoop()
    loop.run()


if __name__ == "__main__":
    main()