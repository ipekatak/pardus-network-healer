"""Arayüz, teşhis motoru ve onarım servisi arasındaki ortak sözleşme.

Bu dosya docs/CONTRACT.md'nin koddaki karşılığıdır. İki dosya birlikte
değiştirilmelidir. Burada yalnızca standart kütüphane kullanılır; böylece
arayüz (PyQt5), servis (python3-dbus) ve teşhis motoru aynı tanımları
içe aktarabilir.

DURUM: TASLAK (v1) — Tenay ve Defne onaylayana kadar değişebilir.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

CONTRACT_VERSION = 1

# --- D-Bus adları -----------------------------------------------------------
BUS_NAME = "tr.edu.etu.NetworkHealer1"
OBJECT_PATH = "/tr/edu/etu/NetworkHealer1"
INTERFACE = "tr.edu.etu.NetworkHealer1"

# D-Bus hata adları (servis bu adlarla hata döndürür)
ERR_NOT_AUTHORIZED = INTERFACE + ".Error.NotAuthorized"
ERR_BUSY = INTERFACE + ".Error.Busy"
ERR_UNKNOWN_REPAIR = INTERFACE + ".Error.UnknownRepair"

# polkit eylem kimlikleri
POLKIT_ACTION_REPAIR = "tr.edu.etu.networkhealer.repair"
POLKIT_ACTION_RESTART_NM = "tr.edu.etu.networkhealer.restart-networkmanager"

# --- Katmanlar (teşhis sırası önemlidir) -------------------------------------
LAYER_LINK = "link"          # arayüz / bağlantı durumu
LAYER_IP = "ip"              # IP adresi ve DHCP kirası
LAYER_GATEWAY = "gateway"    # ağ geçidine erişim
LAYER_DNS = "dns"            # DNS çözümleme
LAYER_INTERNET = "internet"  # dış adrese TCP bağlantısı

LAYERS = [LAYER_LINK, LAYER_IP, LAYER_GATEWAY, LAYER_DNS, LAYER_INTERNET]

# Katman durumu
LAYER_OK = "ok"
LAYER_FAIL = "fail"
LAYER_SKIPPED = "skipped"   # önceki katman başarısız olduğu için sınanmadı
LAYER_UNKNOWN = "unknown"   # yoklama zaman aşımına uğradı / belirsiz

# Genel durum
OVERALL_OK = "ok"
OVERALL_FAULT = "fault"
OVERALL_UNKNOWN = "unknown"

# --- Onarım adımları (karar tablosundaki artan risk sırası) ------------------
STEP_DNS_RELOAD = "dns_reload"                  # otomatik
STEP_REACTIVATE = "reactivate_connection"       # otomatik, önceki adım çözmezse
STEP_NM_RESTART = "nm_restart"                  # kullanıcı onayıyla, son çare

REPAIR_STEPS = [STEP_DNS_RELOAD, STEP_REACTIVATE, STEP_NM_RESTART]
STEPS_REQUIRING_CONFIRMATION = {STEP_NM_RESTART}

# Adım sonucu
STEP_RESULT_OK = "ok"        # adım çalıştı VE yeniden test sorunu çözdü
STEP_RESULT_FAIL = "fail"    # adım çalıştı ama sorun sürüyor ya da adım hata verdi
STEP_RESULT_SKIPPED = "skipped"  # kullanıcı onay vermedi / gerek kalmadı

# Onarım olay türleri (RepairEvent sinyali)
EV_STARTED = "started"
EV_STEP_STARTED = "step_started"
EV_STEP_FINISHED = "step_finished"
EV_CONFIRMATION_REQUIRED = "confirmation_required"
EV_ROLLBACK_STARTED = "rollback_started"
EV_FINISHED = "finished"

# Onarım sonucu (finished olayındaki outcome)
OUTCOME_FIXED = "fixed"                  # internet erişimi geri geldi
OUTCOME_NOT_FIXED = "not_fixed"          # tüm adımlar denendi, sorun sürüyor
OUTCOME_CANCELLED = "cancelled"          # kullanıcı iptal etti (geri alma yapıldı)
OUTCOME_DECLINED = "declined"            # kullanıcı son çare adımı onaylamadı
OUTCOME_ROLLED_BACK = "rolled_back"      # onarım ağı bozdu, önceki ayara dönüldü
OUTCOME_NOT_AUTHORIZED = "not_authorized"  # polkit yetkisi alınamadı
OUTCOME_ERROR = "error"                  # beklenmeyen hata

OUTCOMES = {
    OUTCOME_FIXED, OUTCOME_NOT_FIXED, OUTCOME_CANCELLED, OUTCOME_DECLINED,
    OUTCOME_ROLLED_BACK, OUTCOME_NOT_AUTHORIZED, OUTCOME_ERROR,
}


class ContractError(ValueError):
    """Gelen JSON sözleşmeye uymuyor."""


# --- Veri yapıları -----------------------------------------------------------
@dataclass
class LayerResult:
    id: str
    status: str
    detail: str = ""
    duration_ms: int = 0


@dataclass
class DiagnosisReport:
    timestamp: str
    overall: str
    failed_layer: Optional[str]
    duration_ms: int
    layers: List[LayerResult] = field(default_factory=list)
    version: int = CONTRACT_VERSION

    def layer(self, layer_id: str) -> Optional[LayerResult]:
        for item in self.layers:
            if item.id == layer_id:
                return item
        return None

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DiagnosisReport":
        try:
            layers = [
                LayerResult(
                    id=str(item["id"]),
                    status=str(item["status"]),
                    detail=str(item.get("detail", "")),
                    duration_ms=int(item.get("duration_ms", 0)),
                )
                for item in data["layers"]
            ]
            report = cls(
                timestamp=str(data["timestamp"]),
                overall=str(data["overall"]),
                failed_layer=data.get("failed_layer"),
                duration_ms=int(data.get("duration_ms", 0)),
                layers=layers,
                version=int(data.get("version", CONTRACT_VERSION)),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ContractError("Geçersiz teşhis raporu: %s" % exc) from exc
        report.validate()
        return report

    @classmethod
    def from_json(cls, text: str) -> "DiagnosisReport":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ContractError("Teşhis raporu JSON değil: %s" % exc) from exc
        return cls.from_dict(data)

    def validate(self) -> None:
        if self.overall not in (OVERALL_OK, OVERALL_FAULT, OVERALL_UNKNOWN):
            raise ContractError("Bilinmeyen overall: %r" % self.overall)
        if self.failed_layer is not None and self.failed_layer not in LAYERS:
            raise ContractError("Bilinmeyen failed_layer: %r" % self.failed_layer)
        if self.overall == OVERALL_FAULT and self.failed_layer is None:
            raise ContractError("overall=fault ise failed_layer dolu olmalı")
        for item in self.layers:
            if item.id not in LAYERS:
                raise ContractError("Bilinmeyen katman: %r" % item.id)
            if item.status not in (LAYER_OK, LAYER_FAIL, LAYER_SKIPPED, LAYER_UNKNOWN):
                raise ContractError("Bilinmeyen katman durumu: %r" % item.status)


def parse_event(text: str) -> Dict[str, Any]:
    """RepairEvent sinyalindeki JSON'u çözer ve temel alanları denetler."""
    try:
        event = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ContractError("Onarım olayı JSON değil: %s" % exc) from exc
    if not isinstance(event, dict) or "type" not in event:
        raise ContractError("Onarım olayında 'type' yok")
    kind = event["type"]
    if kind in (EV_STEP_STARTED, EV_STEP_FINISHED, EV_CONFIRMATION_REQUIRED):
        if event.get("step") not in REPAIR_STEPS:
            raise ContractError("Bilinmeyen adım: %r" % event.get("step"))
    if kind == EV_FINISHED and event.get("outcome") not in OUTCOMES:
        raise ContractError("Bilinmeyen outcome: %r" % event.get("outcome"))
    return event
