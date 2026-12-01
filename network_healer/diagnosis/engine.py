"""Katman yoklamaları ve teşhis motoru.

Her yoklama (ok: bool | None, detail: str) döndürür:
  * True  -> katman sağlıklı
  * False -> katman kesin olarak arızalı
  * None  -> belirsiz (komut yok, çıktı okunamadı, geçici durum)

Sistemle konuşan kısımlar (_run, _tcp_reachable, _dns_query, _read_file)
küçük yardımcılarda toplanır; çıktıyı yorumlayan parse_* işlevleri saftır.
Böylece testler gerçek ağ olmadan, kaydedilmiş komut çıktılarıyla çalışır.

Yalnızca standart kütüphane ve Pardus'ta kurulu gelen komutlar kullanılır:
nmcli (NetworkManager), ip (iproute2), ping (iputils).
"""

from __future__ import annotations

import json
import math
import random
import re
import socket
import struct
import subprocess
import time
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from network_healer.common import contract as c
from network_healer.common.eventlog import now_iso

ProbeResult = Tuple[Optional[bool], str]

# Varsayılan zaman aşımları (sn) — ölçümlere göre ayarlanacak
TIMEOUTS = {
    c.LAYER_LINK: 1.0,   # nmcli Pardus VM'de ilk çağrıda ~400 ms sürdü (30.11.2026)
    c.LAYER_IP: 0.5,
    c.LAYER_GATEWAY: 1.0,
    c.LAYER_DNS: 2.0,
    c.LAYER_INTERNET: 2.0,
}

# İnternet yoklamasında denenen adresler (ad çözümlemeye bağımlı olmasın diye IP)
INTERNET_TARGETS = [("1.1.1.1", 443), ("9.9.9.9", 443)]
# DNS yoklamasında sorulan ad
DNS_TEST_NAME = "pardus.org.tr"
# Ağ geçidi ICMP'yi engelliyorsa denenen TCP portları
GATEWAY_TCP_PORTS = [53, 80]
# Teşhis edilen fiziksel bağlantı türleri
LINK_TYPES = ("ethernet", "wifi")
RESOLV_CONF = "/etc/resolv.conf"


# --- sistemle konuşan yardımcılar (testlerde değiştirilir) ---------------------
def _run(cmd: Sequence[str], timeout: float) -> Tuple[Optional[int], str]:
    """Komutu çalıştırır. (çıkış kodu, stdout) döner; komut yoksa / zaman aşımıysa (None, '')."""
    try:
        proc = subprocess.run(
            list(cmd), capture_output=True, text=True, timeout=timeout,
            # C.UTF-8: çıktı İngilizce ve sabit biçimli olsun, ama bağlantı adlarındaki
            # Türkçe karakterler bozulmasın (yalnız "C" -> "Kablolu ba?lant? 1").
            env={"LC_ALL": "C.UTF-8", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return None, ""
    return proc.returncode, proc.stdout


def _read_file(path: str) -> Optional[str]:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return None


def _tcp_reachable(host: str, port: int, timeout: float) -> Optional[bool]:
    """True: bağlantı kuruldu ya da reddedildi (makine yanıt verdi). False: yanıt yok."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except ConnectionRefusedError:
        return True  # RST geldi -> karşı taraf ayakta
    except OSError:
        return False


def _dns_query(server: str, name: str, timeout: float) -> Optional[int]:
    """UDP ile A kaydı sorar. Yanıtın RCODE'unu döner; yanıt yoksa None."""
    qid = random.randint(0, 0xFFFF)
    packet = build_dns_query(name, qid)
    family = socket.AF_INET6 if ":" in server else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sock.sendto(packet, (server, 53))
            deadline = time.monotonic() + timeout
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                sock.settimeout(remaining)
                data, _addr = sock.recvfrom(4096)
                rcode = parse_dns_response(data, qid)
                if rcode is not None:
                    return rcode
    except OSError:  # socket.timeout da OSError'dır
        return None


# --- saf ayrıştırıcılar ------------------------------------------------------------
def parse_nmcli_devices(text: str) -> List[Dict[str, str]]:
    """`nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device` çıktısını ayrıştırır.

    Terse modda alan içindeki ':' karakteri '\\:' olarak kaçırılır.
    """
    devices = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = [p.replace("\\:", ":") for p in re.split(r"(?<!\\):", line)]
        while len(parts) < 4:
            parts.append("")
        devices.append({"device": parts[0], "type": parts[1], "state": parts[2],
                        "connection": parts[3]})
    return devices


def parse_ipv4_addresses(text: str) -> List[Dict[str, object]]:
    """`ip -j -4 addr show` çıktısından loopback dışı, global IPv4 adreslerini çıkarır."""
    result = []
    for iface in json.loads(text or "[]"):
        if iface.get("ifname") == "lo" or "LOOPBACK" in iface.get("flags", []):
            continue
        for info in iface.get("addr_info", []):
            if info.get("family") != "inet" or info.get("scope") != "global":
                continue
            result.append({
                "ifname": iface.get("ifname", "?"),
                "local": info.get("local", "?"),
                "prefixlen": info.get("prefixlen", 0),
                "dynamic": bool(info.get("dynamic", False)),
            })
    return result


def parse_default_gateway(text: str) -> Optional[Tuple[str, str]]:
    """`ip -j -4 route show default` çıktısından (ağ geçidi, arayüz) döndürür."""
    routes = [r for r in json.loads(text or "[]") if r.get("gateway")]
    if not routes:
        return None
    routes.sort(key=lambda r: r.get("metric", 0))
    return routes[0]["gateway"], routes[0].get("dev", "?")


def parse_resolv_conf(text: str) -> List[str]:
    servers = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0] == "nameserver":
            servers.append(fields[1].split("%")[0])  # fe80::1%eth0 -> fe80::1
    return servers


def build_dns_query(name: str, qid: int) -> bytes:
    header = struct.pack("!HHHHHH", qid, 0x0100, 1, 0, 0, 0)  # RD=1, tek soru
    qname = b"".join(bytes([len(label)]) + label.encode("ascii")
                     for label in name.rstrip(".").split(".")) + b"\x00"
    return header + qname + struct.pack("!HH", 1, 1)  # A, IN


def parse_dns_response(data: bytes, qid: int) -> Optional[int]:
    """Bizim sorumuza verilmiş bir yanıtsa RCODE'u, değilse None döner."""
    if len(data) < 12:
        return None
    rid, flags = struct.unpack("!HH", data[:4])
    if rid != qid or not flags & 0x8000:  # QR biti yanıt demek
        return None
    return flags & 0x000F


DNS_RCODES = {0: "NOERROR", 1: "FORMERR", 2: "SERVFAIL", 3: "NXDOMAIN", 5: "REFUSED"}


# --- yoklamalar -----------------------------------------------------------------
def probe_link(timeout: float) -> ProbeResult:
    """NetworkManager'a göre kablolu/kablosuz bir cihaz bağlı mı?"""
    code, out = _run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"], timeout)
    if code is None:
        return None, "nmcli çalıştırılamadı ya da zaman aşımı"
    if code != 0:
        return None, "nmcli hata verdi (NetworkManager çalışıyor mu?)"
    devices = [d for d in parse_nmcli_devices(out) if d["type"] in LINK_TYPES]
    if not devices:
        return False, "Kablolu ya da kablosuz ağ cihazı bulunamadı"
    for d in devices:
        if d["state"].startswith("connected"):
            kind = "kablolu" if d["type"] == "ethernet" else "kablosuz"
            name = " — %s" % d["connection"] if d["connection"] else ""
            return True, "%s bağlı (%s)%s" % (d["device"], kind, name)
    for d in devices:
        if d["state"].startswith("connecting"):
            return None, "%s bağlanıyor (%s)" % (d["device"], d["state"])
    summary = ", ".join("%s: %s" % (d["device"], d["state"]) for d in devices)
    return False, "Bağlı cihaz yok (%s)" % summary


def probe_ip(timeout: float) -> ProbeResult:
    """Loopback dışında bir IPv4 adresi var mı? (DHCP kirası `dynamic` bayrağından)"""
    code, out = _run(["ip", "-j", "-4", "addr", "show"], timeout)
    if code is None or code != 0:
        return None, "ip komutu çalıştırılamadı"
    try:
        addrs = parse_ipv4_addresses(out)
    except (ValueError, TypeError):
        return None, "ip çıktısı okunamadı"
    if not addrs:
        return False, "IPv4 adresi yok (DHCP yanıt vermemiş olabilir)"
    a = addrs[0]
    kind = "DHCP" if a["dynamic"] else "elle ayarlı"
    return True, "%s/%s, %s (%s)" % (a["local"], a["prefixlen"], a["ifname"], kind)


def probe_gateway(timeout: float) -> ProbeResult:
    """Varsayılan ağ geçidi yanıt veriyor mu? Önce ICMP, engelliyse TCP."""
    deadline = time.monotonic() + timeout
    code, out = _run(["ip", "-j", "-4", "route", "show", "default"], timeout)
    if code is None or code != 0:
        return None, "ip route çalıştırılamadı"
    try:
        gw = parse_default_gateway(out)
    except (ValueError, TypeError):
        return None, "ip route çıktısı okunamadı"
    if gw is None:
        return False, "Varsayılan ağ geçidi (route) yok"
    gateway, dev = gw

    remaining = max(deadline - time.monotonic(), 0.2)
    wait = max(1, math.ceil(remaining))  # ping -W tam sayı saniye ister
    code, _ = _run(["ping", "-n", "-c", "1", "-W", str(wait), gateway], wait + 0.5)
    if code == 0:
        return True, "%s yanıt verdi (ICMP, %s)" % (gateway, dev)

    for port in GATEWAY_TCP_PORTS:
        remaining = deadline - time.monotonic()
        if remaining <= 0.05:
            break
        if _tcp_reachable(gateway, port, remaining):
            return True, "%s yanıt verdi (TCP/%d, ICMP engelli)" % (gateway, port)
    return False, "%s yanıt vermedi (ICMP ve TCP)" % gateway


def probe_dns(timeout: float) -> ProbeResult:
    """Yapılandırılmış DNS sunucularından biri sorumuzu yanıtlıyor mu?"""
    text = _read_file(RESOLV_CONF)
    if text is None:
        return None, "%s okunamadı" % RESOLV_CONF
    servers = parse_resolv_conf(text)
    if not servers:
        return False, "Yapılandırılmış DNS sunucusu yok"
    deadline = time.monotonic() + timeout
    errors = []
    for i, server in enumerate(servers):
        remaining = deadline - time.monotonic()
        if remaining <= 0.05:
            break
        per_server = remaining / (len(servers) - i)  # kalan süreyi kalan sunuculara böl
        t0 = time.monotonic()
        rcode = _dns_query(server, DNS_TEST_NAME, per_server)
        ms = int((time.monotonic() - t0) * 1000)
        if rcode in (0, 3):  # NXDOMAIN da sunucunun çalıştığını gösterir
            return True, "%s çözümlendi, sunucu %s (%d ms)" % (DNS_TEST_NAME, server, ms)
        if rcode is None:
            errors.append("%s yanıt vermedi" % server)
        else:
            errors.append("%s: %s" % (server, DNS_RCODES.get(rcode, "RCODE %d" % rcode)))
    waited_ms = int((time.monotonic() - (deadline - timeout)) * 1000)
    return False, "; ".join(errors) + " (%d ms)" % waited_ms


def probe_internet(timeout: float) -> ProbeResult:
    """Dış adreslere TCP bağlantısı kurulabiliyor mu?"""
    deadline = time.monotonic() + timeout
    tried = []
    for i, (host, port) in enumerate(INTERNET_TARGETS):
        remaining = deadline - time.monotonic()
        if remaining <= 0.05:
            break
        per_target = remaining / (len(INTERNET_TARGETS) - i)
        t0 = time.monotonic()
        try:
            with socket.create_connection((host, port), timeout=per_target):
                ms = int((time.monotonic() - t0) * 1000)
                return True, "%s:%d TCP bağlantısı kuruldu (%d ms)" % (host, port, ms)
        except OSError:
            tried.append("%s:%d" % (host, port))
    return False, "%s bağlantısı kurulamadı" % " ve ".join(tried)


PROBES: Dict[str, Callable[[float], ProbeResult]] = {
    c.LAYER_LINK: probe_link,
    c.LAYER_IP: probe_ip,
    c.LAYER_GATEWAY: probe_gateway,
    c.LAYER_DNS: probe_dns,
    c.LAYER_INTERNET: probe_internet,
}


def _safe_probe(fn: Callable[[float], ProbeResult], timeout: float) -> ProbeResult:
    """Yoklamadaki beklenmeyen bir hata tüm teşhisi düşürmesin."""
    try:
        return fn(timeout)
    except Exception as exc:  # noqa: BLE001
        return None, "Yoklama hatası: %s" % exc


def run_diagnosis(probes: Optional[Dict[str, Callable[[float], ProbeResult]]] = None) -> c.DiagnosisReport:
    probes = probes or PROBES
    started = time.monotonic()
    layers = []
    failed: Optional[str] = None
    overall = c.OVERALL_OK
    for layer in c.LAYERS:
        if failed is not None or overall == c.OVERALL_UNKNOWN:
            layers.append(c.LayerResult(layer, c.LAYER_SKIPPED))
            continue
        t0 = time.monotonic()
        ok, detail = _safe_probe(probes[layer], TIMEOUTS[layer])
        ms = int((time.monotonic() - t0) * 1000)
        if ok is True:
            status = c.LAYER_OK
        elif ok is False:
            status = c.LAYER_FAIL
            failed = layer
            overall = c.OVERALL_FAULT
        else:
            status = c.LAYER_UNKNOWN
            overall = c.OVERALL_UNKNOWN
        layers.append(c.LayerResult(layer, status, detail, ms))
    report = c.DiagnosisReport(
        timestamp=now_iso(),
        overall=overall,
        failed_layer=failed,
        duration_ms=int((time.monotonic() - started) * 1000),
        layers=layers,
    )
    report.validate()
    return report
