from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Tuple
from unittest.mock import MagicMock, patch

from network_healer.common import contract as c
from network_healer.service.backup_manager import BackupManager, NetworkSnapshot
from network_healer.service.repair_engine import RepairEngine


def _report(overall: str, failed_layer: str | None = None) -> c.DiagnosisReport:
    layers = [
        c.LayerResult(id=c.LAYER_LINK, status="ok", detail="ok", duration_ms=1),
        c.LayerResult(id=c.LAYER_IP, status="ok", detail="ok", duration_ms=1),
        c.LayerResult(id=c.LAYER_GATEWAY, status="ok", detail="ok", duration_ms=1),
        c.LayerResult(id=c.LAYER_DNS, status="ok", detail="ok", duration_ms=1),
        c.LayerResult(id=c.LAYER_INTERNET, status="ok", detail="ok", duration_ms=1),
    ]
    if overall == c.OVERALL_FAULT and failed_layer:
        for layer in layers:
            if layer.id == failed_layer:
                layer.status = "fail"
                layer.detail = "fail"
                break
    return c.DiagnosisReport(
        timestamp="2026-11-30T17:00:00+03:00",
        overall=overall,
        failed_layer=failed_layer,
        duration_ms=5,
        layers=layers,
    )


def test_backup_manager_capture_and_restore(tmp_path: Path) -> None:
    bm = BackupManager(backup_dir=tmp_path / "backup")
    copied_pairs: List[Tuple[str, str]] = []

    def fake_run(args: List[str], **_kwargs: Any) -> MagicMock:
        m = MagicMock()
        m.returncode = 0
        m.stderr = ""
        if args[:2] == ["nmcli", "-t"]:
            m.stdout = "Wired connection 1:uuid-123:eth0:802-3-ethernet\n"
        elif args[:2] == ["nmcli", "-g"]:
            field = args[2]
            mapping = {
                "ipv4.method": "manual",
                "ipv4.dns": "8.8.8.8",
                "ipv4.ignore-auto-dns": "yes",
            }
            m.stdout = mapping.get(field, "")
        else:
            m.stdout = ""
        return m

    def fake_copy2(src: Any, dst: Any, **_kwargs: Any) -> str:
        src_str, dst_str = str(src), str(dst)
        copied_pairs.append((src_str, dst_str))
        if dst_str != "/etc/resolv.conf":
            Path(dst_str).parent.mkdir(parents=True, exist_ok=True)
            Path(dst_str).touch()
        return dst_str

    with patch("network_healer.service.backup_manager.subprocess.run", side_effect=fake_run):
        with patch("network_healer.service.backup_manager.shutil.copy2", side_effect=fake_copy2):
            snap = bm.capture()
            assert snap.connection_uuid == "uuid-123"
            assert snap.ipv4_dns == "8.8.8.8"

            ok, _msg = bm.restore()
            assert ok is True
            assert any(dst == "/etc/resolv.conf" for _src, dst in copied_pairs)


def test_repair_engine_emits_events_and_finishes() -> None:
    events: List[Dict[str, Any]] = []
    statuses: List[c.DiagnosisReport] = []

    mock_backup = MagicMock(spec=BackupManager)
    mock_backup.capture.return_value = NetworkSnapshot(
        connection_uuid="uuid-123",
        connection_name="eth0",
        device="eth0",
        ipv4_method="auto",
        ipv4_dns="",
        ipv4_ignore_auto_dns="no",
        resolv_conf_backup=None,
    )

    diagnoses = iter([
        _report(c.OVERALL_FAULT, c.LAYER_DNS),
        _report(c.OVERALL_OK),
    ])

    engine = RepairEngine(
        on_event=lambda _rid, payload: events.append(payload),
        on_status=lambda rep: statuses.append(rep),
        backup_manager=mock_backup,
        diagnose_fn=lambda: next(diagnoses),
    )

    with patch.object(engine, "_execute_step", return_value=(True, "ok")):
        rid = engine.start()
        assert rid == "r1"
        deadline = time.monotonic() + 2.0
        while engine.busy and time.monotonic() < deadline:
            time.sleep(0.01)

    assert not engine.busy
    assert any(e["type"] == c.EV_FINISHED and e["outcome"] == c.OUTCOME_FIXED for e in events)
    assert len(statuses) >= 1
    assert statuses[-1].overall == c.OVERALL_OK