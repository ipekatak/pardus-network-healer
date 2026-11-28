#!/usr/bin/env python3
"""Mock senaryolarından ekran görüntüleri üretir (rapor, kullanılabilirlik, README).

    python3 tools/screenshots.py [çıktı_klasörü]     # varsayılan: docs/screenshots

Ekransız çalışır (QT_QPA_PLATFORM=offscreen). Gerçek görünümü Pardus'ta
kontrol etmek için uygulamayı --mock ile açmak daha doğrudur; bu çıktılar
yalnızca hızlı karşılaştırma içindir.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QEventLoop, QTimer  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from network_healer.common.eventlog import EventLog  # noqa: E402
from network_healer.gui.backend.mock import MockBackend  # noqa: E402
from network_healer.gui.main_window import MainWindow  # noqa: E402
from network_healer.gui.style import STYLESHEET  # noqa: E402


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec_()


def wait_until(pred, timeout_ms: int = 5000) -> None:
    waited = 0
    while not pred() and waited < timeout_ms:
        wait(20)
        waited += 20


def shot(widget, path: Path) -> None:
    widget.grab().save(str(path))
    print(path)


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/screenshots")
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv[:1])
    app.setStyleSheet(STYLESHEET)
    log = EventLog("gui", None)

    def window(scenario: str):
        backend = MockBackend(scenario=scenario, step_ms=150, diag_ms=30, poll_ms=10_000)
        win = MainWindow(backend, log)
        win.resize(520, 600)
        win.show()
        backend.start()
        wait(200)
        return backend, win

    for name in ("healthy", "dns", "gateway", "service_down"):
        _, win = window(name)
        shot(win, out / ("01-durum-%s.png" % name))
        if name == "dns":
            win.toggle_details()
            wait(50)
            shot(win, out / "02-durum-dns-ayrintilar.png")
        win.close()

    # Onarım: DNS yenileme sorunu çözer
    _, win = window("dns")
    win.open_repair()
    wait_until(lambda: win.repair_dialog and win.repair_dialog.outcome)
    shot(win.repair_dialog, out / "10-onarim-basarili.png")
    win.repair_dialog.accept()
    win.close()

    # Onarım: son çare onayı
    _, win = window("gateway")
    win.open_repair()
    wait_until(lambda: win.repair_dialog and win.repair_dialog.confirm_box)
    wait(100)
    shot(win.repair_dialog, out / "11-onarim-onay-bekliyor.png")
    shot(win.repair_dialog.confirm_box, out / "12-onay-penceresi.png")
    win.repair_dialog.confirm_box.done(0)
    wait_until(lambda: win.repair_dialog.outcome)
    shot(win.repair_dialog, out / "13-onarim-reddedildi.png")
    win.repair_dialog.accept()
    win.close()

    # Onarım: çözülemedi
    backend, win = window("unfixable")
    win.open_repair()
    wait_until(lambda: win.repair_dialog and win.repair_dialog.confirm_box)
    box = win.repair_dialog.confirm_box
    box.buttons()[0].click()  # Yeniden Başlat
    wait_until(lambda: win.repair_dialog.outcome)
    shot(win.repair_dialog, out / "14-onarim-basarisiz.png")
    win.repair_dialog.accept()
    win.close()

    # İptal penceresi
    _, win = window("unfixable")
    win.open_repair()
    wait(250)
    win.repair_dialog.request_cancel()
    wait(50)
    shot(win.repair_dialog.cancel_box, out / "15-iptal-penceresi.png")
    win.repair_dialog.cancel_box.done(0)
    win.close()

    # Yetki yok
    _, win = window("not_authorized")
    win.open_repair()
    wait_until(lambda: win.repair_dialog and win.repair_dialog.outcome)
    shot(win.repair_dialog, out / "16-yetki-yok.png")
    win.repair_dialog.accept()
    win.close()

    # Geri alma
    _, win = window("rollback")
    win.open_repair()
    wait_until(lambda: win.repair_dialog and win.repair_dialog.outcome)
    shot(win.repair_dialog, out / "17-geri-alindi.png")
    win.repair_dialog.accept()
    win.close()


if __name__ == "__main__":
    main()
