#!/usr/bin/env python3
"""Ölçüm düzeneği: günlükleri okuyup test raporu tablolarını üretir.

Komutlar:
    python3 scripts/measure/measure.py report [--out docs/test-raporu/sonuclar.md]
        inject.jsonl, gui.jsonl, service.jsonl ve measure.jsonl'i okuyup Markdown tablo yazar.

    sudo python3 scripts/measure/measure.py healthy --count 100 --interval 2
        Sağlıklı ağda teşhisi tekrar tekrar çalıştırır (yanlış alarm + teşhis süresi).

    sudo python3 scripts/measure/measure.py resources --match network_healer.service --seconds 120
        Bir sürecin CPU ve bellek kullanımını /proc'tan örnekler.

Günlük biçimi: docs/CONTRACT.md §4. Örnekler measure.jsonl dosyasına yazılır.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from network_healer.common.eventlog import EventLog, default_gui_log_path  # noqa: E402

LOG_DIR = Path("/var/log/network-healer")
DEFAULT_PATHS = {
    "inject": LOG_DIR / "inject.jsonl",
    "service": LOG_DIR / "service.jsonl",
    "measure": LOG_DIR / "measure.jsonl",
}
# Arıza geri alındıktan sonra ağın toparlanması için tanınan süre (yanlış alarm sayılmaz)
RECOVERY_GRACE_S = 15.0
DETECTION_TARGET_MS = 5000  # proje hedefi: arıza 5 sn içinde teşhis edilmeli


# --- günlük okuma -------------------------------------------------------------------
Event = Dict[str, Any]


def parse_ts(text: str) -> float:
    return datetime.fromisoformat(text).timestamp()


def read_jsonl(path: Optional[Path]) -> List[Event]:
    """Bozuk satırları atlar; her olaya sayısal `_t` (epoch sn) ekler."""
    if path is None or not path.exists():
        return []
    events = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                ev = json.loads(line)
                ev["_t"] = parse_ts(ev["ts"])
            except (ValueError, KeyError, TypeError):
                continue
            events.append(ev)
    events.sort(key=lambda e: e["_t"])
    return events


# --- istatistik ---------------------------------------------------------------------
def summarize(values: Iterable[float]) -> Dict[str, float]:
    vals = sorted(values)
    if not vals:
        return {"n": 0}
    p95 = vals[max(0, math.ceil(0.95 * len(vals)) - 1)]  # en yakın sıra yöntemi
    return {"n": len(vals), "mean": statistics.fmean(vals), "median": statistics.median(vals),
            "p95": p95, "min": vals[0], "max": vals[-1]}


def fmt_ms(stats: Dict[str, float]) -> str:
    if not stats.get("n"):
        return "—"
    return "%.0f / %.0f / %.0f / %.0f" % (stats["mean"], stats["median"], stats["p95"], stats["max"])


def pct(part: int, whole: int) -> str:
    return "—" if whole == 0 else "%d/%d (%%%.1f)" % (part, whole, 100.0 * part / whole)


# --- arıza pencereleri --------------------------------------------------------------
@dataclass
class Injection:
    fault: str
    layer: str
    expected_fix: Optional[str]
    start: float
    end: float = math.inf                 # geri alma ya da sonraki enjeksiyon
    engine: Optional[Event] = None        # diagnosis_detected (--verify)
    gui_shown: Optional[Event] = None     # ilk fault_shown
    repairs: List[Tuple[Event, Event]] = field(default_factory=list)


def build_injections(inject_events: List[Event]) -> List[Injection]:
    result: List[Injection] = []
    current: Optional[Injection] = None
    for ev in inject_events:
        kind = ev.get("event")
        if kind == "fault_injected":
            if current is not None and current.end == math.inf:
                current.end = ev["_t"]
            current = Injection(ev.get("fault", "?"), ev.get("layer", "?"),
                                ev.get("expected_fix"), ev["_t"])
            result.append(current)
        elif kind == "diagnosis_detected" and current is not None and current.engine is None:
            current.engine = ev
        elif kind == "fault_restored" and current is not None and current.end == math.inf:
            current.end = ev["_t"]
    return result


def window_of(t: float, injections: List[Injection], grace: float = 0.0) -> Optional[Injection]:
    for inj in injections:
        if inj.start <= t < inj.end + grace:
            return inj
    return None


def attach_gui(injections: List[Injection], gui_events: List[Event]) -> List[Event]:
    """fault_shown ve onarımları pencerelere bağlar; pencere dışı fault_shown'ları döndürür."""
    false_alarms = []
    last_click: Optional[Event] = None
    for ev in gui_events:
        kind = ev.get("event")
        if kind == "fault_shown":
            inj = window_of(ev["_t"], injections)
            if inj is not None:
                if inj.gui_shown is None:
                    inj.gui_shown = ev
            elif window_of(ev["_t"], injections, RECOVERY_GRACE_S) is None:
                false_alarms.append(ev)
        elif kind == "repair_clicked":
            last_click = ev
        elif kind == "repair_result_shown" and last_click is not None:
            inj = window_of(last_click["_t"], injections)
            if inj is not None:
                inj.repairs.append((last_click, ev))
            last_click = None
    return false_alarms


# --- rapor --------------------------------------------------------------------------
def table(headers: List[str], rows: List[List[str]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


def section_detection_engine(injections: List[Injection]) -> str:
    rows = []
    all_ok, all_n, all_times = 0, 0, []
    for fault in sorted({i.fault for i in injections}):
        items = [i for i in injections if i.fault == fault and i.engine is not None]
        ok = sum(1 for i in items if i.engine.get("correct"))
        times = [i.engine["elapsed_ms"] for i in items if i.engine.get("correct")]
        within = sum(1 for t in times if t <= DETECTION_TARGET_MS)
        all_ok, all_n, all_times = all_ok + ok, all_n + len(items), all_times + times
        layer = items[0].layer if items else "—"
        rows.append([fault, layer, pct(ok, len(items)), fmt_ms(summarize(times)),
                     pct(within, len(times))])
    rows.append(["**Toplam**", "", "**%s**" % pct(all_ok, all_n), fmt_ms(summarize(all_times)),
                 pct(sum(1 for t in all_times if t <= DETECTION_TARGET_MS), len(all_times))])
    return ("## 1. Teşhis doğruluğu ve süresi (motor, `inject.py --verify`)\n\n"
            + table(["Arıza", "Beklenen katman", "Doğru teşhis", "Süre ms (ort/medyan/p95/maks)",
                     "≤ 5 sn"], rows))


def section_detection_gui(injections: List[Injection]) -> str:
    rows = []
    for fault in sorted({i.fault for i in injections}):
        items = [i for i in injections if i.fault == fault]
        shown = [i for i in items if i.gui_shown is not None]
        ok = [i for i in shown if i.gui_shown.get("failed_layer") == i.layer]
        times = [(i.gui_shown["_t"] - i.start) * 1000 for i in ok]
        rows.append([fault, pct(len(shown), len(items)), pct(len(ok), len(items)),
                     fmt_ms(summarize(times))])
    if not any(i.gui_shown for i in injections):
        return ("## 2. Arayüzde görünme süresi\n\n_gui.jsonl'de enjeksiyon penceresine düşen "
                "`fault_shown` yok — servis + arayüz ile ölçülmedi._")
    return ("## 2. Arayüzde görünme süresi (`fault_shown.ts − fault_injected.ts`)\n\n"
            + table(["Arıza", "Arayüz gösterdi", "Doğru katman", "Süre ms (ort/medyan/p95/maks)"],
                    rows))


def section_repair(injections: List[Injection]) -> str:
    rows = []
    false_success = 0
    for fault in sorted({i.fault for i in injections}):
        items = [i for i in injections if i.fault == fault]
        pairs = [p for i in items for p in i.repairs]
        if not pairs:
            continue
        fixable = items[0].expected_fix is not None
        fixed = [p for p in pairs if p[1].get("outcome") == "fixed"]
        durations = [p[1].get("duration_ms") or (p[1]["_t"] - p[0]["_t"]) * 1000 for p in fixed]
        if not fixable:
            false_success += len(fixed)
        expected = "fixed" if fixable else "not_fixed"
        outcomes = ", ".join("%s×%d" % (o, sum(1 for p in pairs if p[1].get("outcome") == o))
                             for o in sorted({p[1].get("outcome") for p in pairs}))
        rows.append([fault, expected, pct(len(fixed), len(pairs)), outcomes,
                     fmt_ms(summarize(durations))])
    if not rows:
        return ("## 3. Onarım\n\n_gui.jsonl'de enjeksiyon sırasında `repair_clicked` → "
                "`repair_result_shown` yok — onarım ölçülmedi._")
    verdict = ("**Yanlış \"başarılı\": %d** (çözülemez arızada `fixed` gösterilen onarım sayısı; "
               "0 olmalı)" % false_success)
    return ("## 3. Onarım başarısı ve süresi (`repair_clicked` → `repair_result_shown`)\n\n"
            + table(["Arıza", "Beklenen", "fixed", "Sonuçlar", "Onarım süresi ms "
                     "(ort/medyan/p95/maks)"], rows) + "\n\n" + verdict)


def section_false_alarms(measure_events: List[Event], gui_false: List[Event]) -> str:
    samples = [e for e in measure_events if e.get("event") == "healthy_sample"]
    lines = ["## 4. Sağlıklı ağda yanlış alarm"]
    if samples:
        faults = [s for s in samples if s.get("overall") == "fault"]
        unknown = [s for s in samples if s.get("overall") == "unknown"]
        times = [s["duration_ms"] for s in samples if "duration_ms" in s]
        rows = [["Teşhis motoru (`measure.py healthy`)", len(samples), pct(len(faults), len(samples)),
                 pct(len(unknown), len(samples)), fmt_ms(summarize(times))]]
        lines.append(table(["Kaynak", "Örnek", "Yanlış \"arıza\"", "Belirsiz",
                            "Teşhis süresi ms (ort/medyan/p95/maks)"], rows))
        layers = sorted({s.get("failed_layer") for s in faults} - {None})
        if layers:
            lines.append("Yanlış alarm veren katmanlar: " + ", ".join(layers))
    else:
        lines.append("_measure.jsonl'de `healthy_sample` yok — `measure.py healthy` çalıştırılmadı._")
    lines.append("Arayüzde enjeksiyon dışı `fault_shown`: **%d**" % len(gui_false))
    return "\n\n".join(lines)


def section_resources(measure_events: List[Event]) -> str:
    samples = [e for e in measure_events if e.get("event") == "resource_sample"]
    if not samples:
        return "## 5. Kaynak kullanımı\n\n_`measure.py resources` çalıştırılmadı._"
    rows = []
    for name in sorted({s.get("process", "?") for s in samples}):
        items = [s for s in samples if s.get("process") == name]
        cpu = summarize(s["cpu_percent"] for s in items)
        rss = summarize(s["rss_kb"] / 1024 for s in items)
        rows.append([name, cpu["n"], "%.2f / %.2f" % (cpu["mean"], cpu["max"]),
                     "%.1f / %.1f" % (rss["mean"], rss["max"])])
    return ("## 5. Kaynak kullanımı\n\n"
            + table(["Süreç", "Örnek", "CPU % (ort/maks)", "Bellek MB (ort/maks)"], rows))


def build_report(paths: Dict[str, Optional[Path]]) -> str:
    inject_events = read_jsonl(paths.get("inject"))
    gui_events = read_jsonl(paths.get("gui"))
    measure_events = read_jsonl(paths.get("measure"))
    injections = build_injections(inject_events)
    gui_false = attach_gui(injections, gui_events)

    head = ["# Ölçüm sonuçları", "",
            "Üretildi: %s · enjeksiyon: %d · gui olayı: %d · ölçüm örneği: %d" % (
                datetime.now().astimezone().isoformat(timespec="seconds"),
                len(injections), len(gui_events), len(measure_events)),
            "", "Kaynaklar: " + ", ".join("`%s`" % p for p in paths.values() if p)]
    parts = ["\n".join(head)]
    parts.append(section_detection_engine(injections) if injections else
                 "## 1. Teşhis doğruluğu\n\n_inject.jsonl'de enjeksiyon yok._")
    parts.append(section_detection_gui(injections))
    parts.append(section_repair(injections))
    parts.append(section_false_alarms(measure_events, gui_false))
    parts.append(section_resources(measure_events))
    return "\n\n".join(parts) + "\n"


# --- örnekleyiciler -----------------------------------------------------------------
def measure_log(path: Optional[str]) -> EventLog:
    return EventLog("measure", Path(path) if path else DEFAULT_PATHS["measure"])


def cmd_healthy(args) -> int:
    from network_healer.diagnosis import run_diagnosis

    log = measure_log(args.log)
    bad = 0
    for i in range(args.count):
        report = run_diagnosis()
        log.write("healthy_sample", overall=report.overall, failed_layer=report.failed_layer,
                  duration_ms=report.duration_ms)
        if report.overall != "ok":
            bad += 1
            print("[%d] %s %s" % (i + 1, report.overall, report.failed_layer), flush=True)
        elif (i + 1) % 10 == 0:
            print("[%d/%d] ok (yanlış/belirsiz şu ana kadar: %d)" % (i + 1, args.count, bad),
                  flush=True)
        if i + 1 < args.count:
            time.sleep(args.interval)
    print("Bitti: %d örnekte %d yanlış/belirsiz sonuç" % (args.count, bad))
    return 0


def find_pids(pattern: str) -> List[int]:
    me = os.getpid()
    pids = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == me:
            continue
        try:
            cmdline = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        if pattern in cmdline and "measure.py" not in cmdline:
            pids.append(int(entry.name))
    return pids


def read_proc(pid: int) -> Tuple[int, int]:
    """(utime+stime clock tick, RSS kB)"""
    stat = Path("/proc/%d/stat" % pid).read_text()
    fields = stat[stat.rindex(")") + 2:].split()  # süreç adı boşluk içerebilir
    ticks = int(fields[11]) + int(fields[12])      # utime, stime (stat'ta 14. ve 15. alan)
    rss = 0
    for line in Path("/proc/%d/status" % pid).read_text().splitlines():
        if line.startswith("VmRSS:"):
            rss = int(line.split()[1])
    return ticks, rss


def cmd_resources(args) -> int:
    pids = find_pids(args.match)
    if not pids:
        print("'%s' içeren süreç bulunamadı." % args.match)
        return 1
    pid = pids[0]
    print("Süreç %d izleniyor (%d sn, %.1f sn aralıkla)" % (pid, args.seconds, args.interval))
    log = measure_log(args.log)
    hz = os.sysconf("SC_CLK_TCK")
    prev_ticks, _ = read_proc(pid)
    prev_t = time.monotonic()
    end = prev_t + args.seconds
    cpu_vals, rss_vals = [], []
    while time.monotonic() < end:
        time.sleep(args.interval)
        try:
            ticks, rss = read_proc(pid)
        except OSError:
            print("Süreç sonlandı.")
            break
        now = time.monotonic()
        cpu = 100.0 * (ticks - prev_ticks) / hz / (now - prev_t)
        prev_ticks, prev_t = ticks, now
        cpu_vals.append(cpu)
        rss_vals.append(rss)
        log.write("resource_sample", process=args.name or args.match, pid=pid,
                  cpu_percent=round(cpu, 2), rss_kb=rss)
    if cpu_vals:
        print("CPU %%: ort %.2f, maks %.2f · Bellek: maks %.1f MB"
              % (statistics.fmean(cpu_vals), max(cpu_vals), max(rss_vals) / 1024))
    return 0


def cmd_report(args) -> int:
    paths = {
        "inject": Path(args.inject) if args.inject else DEFAULT_PATHS["inject"],
        "gui": Path(args.gui) if args.gui else default_gui_log_path(),
        "service": Path(args.service) if args.service else DEFAULT_PATHS["service"],
        "measure": Path(args.measure) if args.measure else DEFAULT_PATHS["measure"],
    }
    text = build_report(paths)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print("Yazıldı: %s" % args.out)
    else:
        print(text)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Network Healer ölçüm düzeneği")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("report", help="Günlüklerden Markdown rapor üret")
    for name in ("inject", "gui", "service", "measure"):
        r.add_argument("--" + name, help="%s.jsonl yolu" % name)
    r.add_argument("--out", help="Markdown çıktı dosyası (yoksa ekrana)")

    h = sub.add_parser("healthy", help="Sağlıklı ağda teşhisi tekrarla")
    h.add_argument("--count", type=int, default=100)
    h.add_argument("--interval", type=float, default=2.0)
    h.add_argument("--log")

    s = sub.add_parser("resources", help="Sürecin CPU/bellek kullanımını örnekle")
    s.add_argument("--match", required=True, help="cmdline'da aranacak metin")
    s.add_argument("--name", help="Raporda görünecek ad")
    s.add_argument("--seconds", type=float, default=120)
    s.add_argument("--interval", type=float, default=1.0)
    s.add_argument("--log")

    args = p.parse_args(argv)
    return {"report": cmd_report, "healthy": cmd_healthy, "resources": cmd_resources}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
