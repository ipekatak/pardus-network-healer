import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(scope="session")
def qapp():
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    yield app


def wait_until(pred, timeout_ms=5000):
    from PyQt5.QtCore import QEventLoop, QTimer
    waited = 0
    while not pred():
        if waited >= timeout_ms:
            raise AssertionError("zaman aşımı: koşul sağlanmadı")
        loop = QEventLoop()
        QTimer.singleShot(10, loop.quit)
        loop.exec_()
        waited += 10
