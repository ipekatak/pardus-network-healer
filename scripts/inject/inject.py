#!/usr/bin/env python3
"""Hata enjeksiyonu: ağı bilerek bozar ve geri getirir. YALNIZCA Pardus VM'de!

Kullanım (root gerekir):
    sudo python3 scripts/inject/inject.py list
    sudo python3 scripts/inject/inject.py break dns --verify
    sudo python3 scripts/inject/inject.py restore dns
    sudo python3 scripts/inject/inject.py restore all

Her bozma/onarma /var/log/network-healer/inject.jsonl dosyasına yazılır
(docs/CONTRACT.md §4). Teşhis süresi = gui.jsonl'deki fault_shown.ts − fault_injected.ts.

--verify: bozduktan sonra teşhisi doğrudan (arayüz/servis olmadan) tekrar tekrar
çalıştırır, arızayı ilk gördüğü anı `diagnosis_detected` olarak günlüğe yazar.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from network_healer.common import contract as c  # noqa: E402
from network_healer.common.eventlog import EventLog  # noqa: E402

LOG_PATH = Path("/var/log/network-healer/inject.jsonl")
STATE_PATH = Path("/run/network-healer-inject.json")  # yeniden başlatınca silinir
RESOLV_CONF = Path("/etc/resolv.conf")
NFT_TABLE = "nh_inject"
# Loopback: sorgu makineden çıkmaz, orada DNS sunucusu da yok -> yanıt gelmez.
# Dış bir adres (ör. 192.0.2.53) olmaz: bazı modem/sağlayıcılar 53. porttaki her
# sorguyu kendisi yanıtlıyor, arıza oluşmuyor (bir ev ağında görüldü, 03.12.2026).
BLACKHOLE_DNS = "127.0.0.2"
PRECHECK_TIMEOUT = 1.0  # sn


# --- yardımcılar -------------------------------------------------------------------
def run(cmd: List[str], check: bool = True) -> str:
    print("  $ " + " ".join(cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          env={**os.environ, "LC_ALL": "C.UTF-8"})
    if check and proc.returncode != 0:
        raise SystemExit("Komut başarısız (%d): %s\n%s" % (proc.returncode, " ".join(cmd),
                                                           proc.stderr.strip()))
    return proc.stdout


def default_route() -> Optional[Dict[str, str]]:
    routes = json.loads(run(["ip", "-j", "-4", "route", "show", "default"], check=False) or "[]")
    routes = [r for r in routes if r.get("gateway")]
    return routes[0] if routes else None


def active_connection(device: str) -> Optional[Dict[str, str]]:
    out = run(["nmcli", "-t", "-f", "UUID,DEVICE,NAME", "connection", "show", "--active"],
              check=False)
    for line in out.splitlines():
        parts = line.split(":", 2)
        if len(parts) == 3 and parts[1] == device:
            return {"uuid": parts[0], "name": parts[2]}
    return None


def save_state(state: Dict[str, str]) -> None:
    STATE_PATH.write_text(json.dumps(state), encoding="utf-8")


def load_state() -> Dict[str, str]:
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def capture_state() -> Dict[str, str]:
    """Bozmadan önce cihazı ve bağlantıyı kaydet; geri getirirken lazım olacak."""
    state = load_state()
    route = default_route()
    if route:
        state["device"] = route["dev"]
        state["gateway"] = route["gateway"]
        conn = active_connection(route["dev"])
        if conn:
            state["uuid"] = conn["uuid"]
    if "device" not in state:
        raise SystemExit("Varsayılan route yok — ağ zaten bozuk görünüyor. Önce: restore all")
    save_state(state)
    return state


def nft(*rules: str) -> None:
    if not shutil.which("nft"):
        raise SystemExit("nft bulunamadı. Kurun: sudo apt install nftables")
    run(["nft", "add", "table", "inet", NFT_TABLE])
    run(["nft", "add", "chain", "inet", NFT_TABLE, "out",
         "{ type filter hook output priority 0 ; policy accept ; }"])
    for rule in rules:
        run(["nft", "add", "rule", "inet", NFT_TABLE, "out"] + rule.split())


def nft_clear() -> None:
    run(["nft", "delete", "table", "inet", NFT_TABLE], check=False)


def reconnect(state: Dict[str, str]) -> None:
    if state.get("uuid"):
        run(["nmcli", "connection", "up", state["uuid"]], check=False)
    elif state.get("device"):
        run(["nmcli", "device", "connect", state["device"]], check=False)


# --- arızalar -----------------------------------------------------------------------
@dataclass(frozen=True)
class Fault:
    layer: str                 # teşhisin göstermesi beklenen failed_layer
    fixable_by: Optional[str]  # hangi onarım adımı çözmeli (None: hiçbiri)
    description: str
    do_break: Callable[[Dict[str, str]], None]
    do_restore: Callable[[Dict[str, str]], None]
    # Bozmadan önce: arıza bu ortamda gerçekten oluşacak mı? Sorun varsa açıklama döner.
    # Arıza oluşmazsa --verify bunu "yanlış teşhis" diye yazar, ölçüm sessizce bozulur.
    precheck: Optional[Callable[[], Optional[str]]] = None


def _break_link(s):
    run(["nmcli", "device", "disconnect", s["device"]])


def _break_ip(s):
    run(["ip", "-4", "addr", "flush", "dev", s["device"]])


def _break_gateway(s):
    run(["ip", "-4", "route", "del", "default"])


def _break_dns(s):
    backup = Path(str(STATE_PATH) + ".resolv")
    if RESOLV_CONF.exists() and not backup.exists():
        shutil.copy2(RESOLV_CONF, backup, follow_symlinks=True)
    text = "# network-healer inject: dns\nnameserver %s\n" % BLACKHOLE_DNS
    if RESOLV_CONF.is_symlink():
        RESOLV_CONF.unlink()
    RESOLV_CONF.write_text(text, encoding="utf-8")
    print("  /etc/resolv.conf -> nameserver %s" % BLACKHOLE_DNS)


def _restore_dns(s):
    run(["nmcli", "general", "reload", "dns"], check=False)
    backup = Path(str(STATE_PATH) + ".resolv")
    try:
        current = RESOLV_CONF.read_text(encoding="utf-8", errors="replace")
    except OSError:
        current = BLACKHOLE_DNS  # dosya yoksa da yedekten dön
    if BLACKHOLE_DNS in current and backup.exists():
        shutil.copy2(backup, RESOLV_CONF)  # NM yeniden yazmadıysa yedekten dön
    backup.unlink(missing_ok=True)


def _precheck_dns() -> Optional[str]:
    """Kara delik adresi yanıt veriyorsa DNS arızası oluşmaz."""
    from network_healer.diagnosis import engine

    rcode = engine._dns_query(BLACKHOLE_DNS, engine.DNS_TEST_NAME, PRECHECK_TIMEOUT)
    if rcode is None:
        return None
    return ("%s DNS sorgusunu yanıtladı (makinede 53. portu dinleyen bir sunucu var mı? "
            "ss -lunp | grep :53)" % BLACKHOLE_DNS)


def _break_dns_block(s):
    nft("udp dport 53 drop", "tcp dport 53 drop")


def _break_internet(s):
    # Yerel ağ, ağ geçidi ve DNS çalışsın; dışarıya giden TCP/ICMP düşsün.
    nft("ip daddr 10.0.0.0/8 accept", "ip daddr 172.16.0.0/12 accept",
        "ip daddr 192.168.0.0/16 accept", "ip daddr 127.0.0.0/8 accept",
        "udp dport 53 accept", "tcp dport 53 accept",
        "meta l4proto tcp drop", "meta l4proto icmp drop")


FAULTS: Dict[str, Fault] = {
    "link": Fault(c.LAYER_LINK, c.STEP_REACTIVATE,
                  "Cihazın bağlantısını kes (nmcli device disconnect)",
                  _break_link, reconnect),
    "ip": Fault(c.LAYER_IP, c.STEP_REACTIVATE,
                "IPv4 adresini sil (ip addr flush)",
                _break_ip, reconnect),
    "gateway": Fault(c.LAYER_GATEWAY, c.STEP_REACTIVATE,
                     "Varsayılan route'u sil (ip route del default)",
                     _break_gateway, reconnect),
    "dns": Fault(c.LAYER_DNS, c.STEP_DNS_RELOAD,
                 "resolv.conf'u çalışmayan bir sunucuya yönlendir",
                 _break_dns, _restore_dns, precheck=_precheck_dns),
    "dns-block": Fault(c.LAYER_DNS, None,
                       "Güvenlik duvarıyla tüm DNS trafiğini engelle (onarım çözemez)",
                       _break_dns_block, lambda s: nft_clear()),
    "internet": Fault(c.LAYER_INTERNET, None,
                      "Dış adreslere TCP/ICMP'yi engelle (onarım çözemez)",
                      _break_internet, lambda s: nft_clear()),
}


# --- doğrulama ----------------------------------------------------------------------
def verify(fault: Fault, log: EventLog, timeout: float) -> int:
    from network_healer.diagnosis import run_diagnosis

    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        report = run_diagnosis()
        if report.failed_layer is not None or report.overall == c.OVERALL_UNKNOWN:
            elapsed = int((time.monotonic() - t0) * 1000)
            correct = report.failed_layer == fault.layer
            log.write("diagnosis_detected", failed_layer=report.failed_layer,
                      overall=report.overall, expected=fault.layer, correct=correct,
                      elapsed_ms=elapsed)
            print("\nTeşhis: overall=%s failed_layer=%s (beklenen: %s) — %d ms"
                  % (report.overall, report.failed_layer, fault.layer, elapsed))
            for layer in report.layers:
                print("  %-9s %-8s %s" % (layer.id, layer.status, layer.detail))
            print("SONUÇ: %s" % ("DOĞRU ✓" if correct else "YANLIŞ ✗"))
            return 0 if correct else 1
        time.sleep(0.2)
    log.write("diagnosis_detected", failed_layer=None, expected=fault.layer, correct=False,
              elapsed_ms=int(timeout * 1000))
    print("\nSONUÇ: %.0f sn içinde arıza görülmedi ✗" % timeout)
    return 1


# --- komut satırı -------------------------------------------------------------------
def require_vm(force: bool) -> None:
    if os.geteuid() != 0:
        raise SystemExit("root gerekir: sudo python3 %s ..." % sys.argv[0])
    virt = subprocess.run(["systemd-detect-virt"], capture_output=True, text=True).stdout.strip()
    if virt in ("", "none") and not force:
        raise SystemExit("Bu bir sanal makine değil gibi görünüyor (%r). Ağı gerçek makinede "
                         "bozmamak için durdum. Eminseniz --force ekleyin." % virt)


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Ağ arızası enjeksiyonu (yalnızca VM)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="Arızaları listele")
    b = sub.add_parser("break", help="Arızayı uygula")
    b.add_argument("fault", choices=sorted(FAULTS))
    b.add_argument("--verify", action="store_true", help="Teşhisin arızayı bulduğunu doğrula")
    b.add_argument("--timeout", type=float, default=15.0)
    b.add_argument("--force", action="store_true")
    r = sub.add_parser("restore", help="Arızayı geri al")
    r.add_argument("fault", choices=sorted(FAULTS) + ["all"])
    r.add_argument("--force", action="store_true")
    args = p.parse_args(argv)

    if args.cmd == "list":
        for name, f in FAULTS.items():
            fix = f.fixable_by or "— (çözülemez)"
            print("%-10s katman=%-9s çözen adım=%-22s %s" % (name, f.layer, fix, f.description))
        return 0

    require_vm(args.force)
    log = EventLog("inject", LOG_PATH)

    if args.cmd == "break":
        fault = FAULTS[args.fault]
        problem = fault.precheck() if fault.precheck else None
        if problem:
            raise SystemExit("Arıza oluşturulamaz, hiçbir şey değiştirilmedi: %s" % problem)
        state = capture_state()
        print("Bozuluyor: %s — %s" % (args.fault, fault.description))
        fault.do_break(state)
        log.write("fault_injected", fault=args.fault, layer=fault.layer,
                  expected_fix=fault.fixable_by, device=state.get("device"))
        print("Tamam. Geri almak için: sudo python3 %s restore %s" % (sys.argv[0], args.fault))
        return verify(fault, log, args.timeout) if args.verify else 0

    state = load_state()
    names = list(FAULTS) if args.fault == "all" else [args.fault]
    for name in names:
        print("Geri alınıyor: %s" % name)
        FAULTS[name].do_restore(state)
    if args.fault == "all":
        nft_clear()
    log.write("fault_restored", fault=args.fault)
    print("Tamam. Kontrol: python3 -m network_healer.diagnosis")
    return 0


if __name__ == "__main__":
    sys.exit(main())
