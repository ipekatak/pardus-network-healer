"""Katman yoklamaları — İSKELET. Defne dolduracak.

Her yoklama (ok: bool | None, detail: str) döndürür; None = belirsiz/zaman aşımı.
run_diagnosis() sözleşmedeki rapor biçimini üretir; bu kısım hazır, yoklamalar doldurulacak.
"""

from __future__ import annotations

import time
from typing import Callable, Dict, Optional, Tuple

from network_healer.common import contract as c
from network_healer.common.eventlog import now_iso

ProbeResult = Tuple[Optional[bool], str]

# Varsayılan zaman aşımları (sn) — ölçümlere göre ayarlanacak
TIMEOUTS = {
    c.LAYER_LINK: 0.5,
    c.LAYER_IP: 0.5,
    c.LAYER_GATEWAY: 1.0,
    c.LAYER_DNS: 2.0,
    c.LAYER_INTERNET: 2.0,
}


def probe_link(timeout: float) -> ProbeResult:
    """TODO(Defne): NetworkManager'dan etkin bağlantı/cihaz durumu."""
    return None, "henüz uygulanmadı"


def probe_ip(timeout: float) -> ProbeResult:
    """TODO(Defne): IPv4 adresi ve DHCP kirası."""
    return None, "henüz uygulanmadı"


def probe_gateway(timeout: float) -> ProbeResult:
    """TODO(Defne): ağ geçidi erişimi (ICMP + ICMP engelliyse TCP; ara rapor Bölüm 7)."""
    return None, "henüz uygulanmadı"


def probe_dns(timeout: float) -> ProbeResult:
    """TODO(Defne): ad çözümleme (yapılandırılmış DNS sunucusu ile)."""
    return None, "henüz uygulanmadı"


def probe_internet(timeout: float) -> ProbeResult:
    """TODO(Defne): dış adrese TCP bağlantısı."""
    return None, "henüz uygulanmadı"


PROBES: Dict[str, Callable[[float], ProbeResult]] = {
    c.LAYER_LINK: probe_link,
    c.LAYER_IP: probe_ip,
    c.LAYER_GATEWAY: probe_gateway,
    c.LAYER_DNS: probe_dns,
    c.LAYER_INTERNET: probe_internet,
}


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
        ok, detail = probes[layer](TIMEOUTS[layer])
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
