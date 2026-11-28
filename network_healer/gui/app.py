"""Uygulama giriş noktası.

    python3 -m network_healer.gui                 # gerçek servis (system bus)
    python3 -m network_healer.gui --session       # gerçek/mock servis, session bus
    python3 -m network_healer.gui --mock          # sahte servis (D-Bus gerekmez)
    python3 -m network_healer.gui --mock --scenario dns
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from network_healer.common.eventlog import EventLog, default_gui_log_path

from . import texts as T
from .style import STYLESHEET


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    from network_healer.mock.engine import SCENARIOS

    p = argparse.ArgumentParser(prog="network-healer", description=T.APP_NAME)
    p.add_argument("--mock", action="store_true",
                   help="Gerçek servis yerine sahte servis kullan (D-Bus gerekmez).")
    p.add_argument("--scenario", default="healthy", choices=sorted(SCENARIOS),
                   help="--mock ile başlangıç senaryosu.")
    p.add_argument("--session", action="store_true",
                   help="System bus yerine session bus kullan (geliştirme).")
    p.add_argument("--log", type=Path, default=None,
                   help="Günlük dosyası (varsayılan: ~/.local/state/network-healer/gui.jsonl)")
    p.add_argument("--no-log", action="store_true", help="Günlük yazma.")
    return p.parse_args(argv)


def make_backend(args: argparse.Namespace):
    if args.mock:
        from .backend.mock import MockBackend
        return MockBackend(scenario=args.scenario)
    from .backend.dbus_client import DBusBackend
    return DBusBackend(session_bus=args.session)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv[:1])
    app.setApplicationName(T.APP_NAME)
    app.setDesktopFileName("tr.edu.etu.NetworkHealer")
    app.setStyleSheet(STYLESHEET)
    from PyQt5.QtGui import QIcon
    icon = QIcon.fromTheme("network-healer")
    if icon.isNull():
        local = Path(__file__).resolve().parents[2] / "data" / "icons" / "network-healer.svg"
        icon = QIcon(str(local))
    app.setWindowIcon(icon)

    from .main_window import MainWindow

    log = EventLog("gui", None if args.no_log else (args.log or default_gui_log_path()))
    backend = make_backend(args)
    window = MainWindow(backend, log)
    log.write("app_started", backend=backend.name)
    window.show()
    backend.start()
    code = app.exec_()
    log.write("app_closed")
    return code
