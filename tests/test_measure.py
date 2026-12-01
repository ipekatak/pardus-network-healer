"""Ölçüm betiği — sentetik günlüklerle hesap denetimi."""

import importlib.util
import json
import sys
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "measure", Path(__file__).resolve().parents[1] / "scripts" / "measure" / "measure.py")
measure = importlib.util.module_from_spec(SPEC)
sys.modules["measure"] = measure
SPEC.loader.exec_module(measure)


def ts(sec):
    return "2026-12-01T10:%02d:%06.3f+03:00" % (sec // 60, sec % 60)


def write(path, events):
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
    return path


INJECT = [
    {"ts": ts(0), "event": "fault_injected", "fault": "dns", "layer": "dns",
     "expected_fix": "dns_reload"},
    {"ts": ts(2.1), "event": "diagnosis_detected", "failed_layer": "dns", "correct": True,
     "elapsed_ms": 2100},
    {"ts": ts(20), "event": "fault_restored", "fault": "dns"},
    {"ts": ts(40), "event": "fault_injected", "fault": "internet", "layer": "internet",
     "expected_fix": None},
    {"ts": ts(42), "event": "diagnosis_detected", "failed_layer": "dns", "correct": False,
     "elapsed_ms": 2000},
    {"ts": ts(60), "event": "fault_restored", "fault": "internet"},
]
GUI = [
    {"ts": ts(3), "event": "fault_shown", "failed_layer": "dns"},
    {"ts": ts(5), "event": "repair_clicked"},
    {"ts": ts(8), "event": "repair_result_shown", "outcome": "fixed", "duration_ms": 3000},
    {"ts": ts(43), "event": "fault_shown", "failed_layer": "internet"},
    {"ts": ts(45), "event": "repair_clicked"},
    {"ts": ts(50), "event": "repair_result_shown", "outcome": "fixed", "duration_ms": 5000},
    {"ts": ts(65), "event": "fault_shown", "failed_layer": "gateway"},   # toparlanma payı içinde
    {"ts": ts(200), "event": "fault_shown", "failed_layer": "dns"},      # gerçek yanlış alarm
]
MEASURE = [
    {"ts": ts(300 + i), "event": "healthy_sample", "overall": "ok" if i else "fault",
     "failed_layer": None if i else "dns", "duration_ms": 100 + i} for i in range(10)
] + [{"ts": ts(400), "event": "resource_sample", "process": "servis", "cpu_percent": 1.5,
      "rss_kb": 30720}]


def test_summarize():
    s = measure.summarize([100, 200, 300, 400])
    assert s["n"] == 4 and s["mean"] == 250 and s["median"] == 250 and s["max"] == 400
    assert s["p95"] == 400
    assert measure.summarize([]) == {"n": 0}


def test_bad_lines_are_skipped(tmp_path):
    p = tmp_path / "x.jsonl"
    p.write_text('{"ts": "%s", "event": "a"}\nnot json\n{"no_ts": 1}\n' % ts(1), encoding="utf-8")
    assert [e["event"] for e in measure.read_jsonl(p)] == ["a"]
    assert measure.read_jsonl(tmp_path / "yok.jsonl") == []


def test_injection_windows_and_gui_matching():
    inj = measure.build_injections([dict(e, _t=measure.parse_ts(e["ts"])) for e in INJECT])
    assert [i.fault for i in inj] == ["dns", "internet"]
    assert inj[0].end - inj[0].start == 20
    gui = [dict(e, _t=measure.parse_ts(e["ts"])) for e in GUI]
    false_alarms = measure.attach_gui(inj, gui)
    assert inj[0].gui_shown["failed_layer"] == "dns"
    assert len(inj[0].repairs) == 1 and len(inj[1].repairs) == 1
    assert [e["failed_layer"] for e in false_alarms] == ["dns"]  # 65. sn payın içinde sayılmaz


def test_full_report(tmp_path):
    paths = {
        "inject": write(tmp_path / "inject.jsonl", INJECT),
        "gui": write(tmp_path / "gui.jsonl", GUI),
        "measure": write(tmp_path / "measure.jsonl", MEASURE),
    }
    text = measure.build_report(paths)
    assert "1/2 (%50.0)" in text                  # motor doğruluğu: dns doğru, internet yanlış
    assert "Yanlış \"başarılı\": 1" in text      # çözülemez internette fixed gösterildi
    assert "1/10 (%10.0)" in text                 # sağlıklı ağda 1 yanlış alarm
    assert "enjeksiyon dışı `fault_shown`: **1**" in text
    assert "| servis | 1 | 1.50 / 1.50 | 30.0 / 30.0 |" in text


def test_report_with_no_logs(tmp_path):
    text = measure.build_report({"inject": tmp_path / "yok.jsonl"})
    assert "enjeksiyon yok" in text and "çalıştırılmadı" in text
