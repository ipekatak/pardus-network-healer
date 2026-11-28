"""Zaman damgalı ortak günlük (JSON Lines).

Her satır tek bir JSON nesnesidir:
    {"ts": "2026-11-28T12:00:00.123+03:00", "component": "gui", "event": "fault_shown", ...}

Ölçümler (teşhis süresi, onarım süresi) farklı bileşenlerin günlüklerindeki
`ts` alanları karşılaştırılarak hesaplanır; bu yüzden tüm bileşenler aynı
saat ve aynı formatı kullanmalıdır. Ayrıntı: docs/CONTRACT.md §4.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Optional


def now_iso() -> str:
    """Yerel saat diliminde, milisaniye hassasiyetli ISO 8601 zaman damgası."""
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def default_gui_log_path() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(Path.home(), ".local", "state")
    return Path(base) / "network-healer" / "gui.jsonl"


class EventLog:
    def __init__(self, component: str, path: Optional[Path] = None) -> None:
        self.component = component
        self.path = path
        self._lock = threading.Lock()
        if self.path is not None:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                self.path = None  # günlük yazılamıyorsa uygulama yine çalışmalı

    def write(self, event: str, **fields: Any) -> dict:
        record = {"ts": now_iso(), "component": self.component, "event": event}
        record.update(fields)
        if self.path is not None:
            line = json.dumps(record, ensure_ascii=False)
            with self._lock:
                try:
                    with open(self.path, "a", encoding="utf-8") as fh:
                        fh.write(line + "\n")
                except OSError:
                    pass
        return record
