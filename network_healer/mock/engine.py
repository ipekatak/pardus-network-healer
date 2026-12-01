"""Sahte (mock) teşhis + onarım servisi.

Gerçek servis hazır olana kadar arayüzü geliştirmek, kullanılabilirlik
çalışması yapmak ve demo provası için kullanılır. Qt'ye ya da D-Bus'a
bağımlı değildir: zamanlama `schedule(delay_ms, fn)` ile dışarıdan verilir.

  * gui/backend/mock.py      -> QTimer ile, arayüzün içinde çalışır
  * tools/mock_dbus_service.py -> GLib ile, gerçek D-Bus üzerinde çalışır

Davranış docs/CONTRACT.md'deki gerçek servisin davranışını taklit eder.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from network_healer.common import contract as c
from network_healer.common.eventlog import now_iso

DBUS_SERVICE_UNKNOWN = "org.freedesktop.DBus.Error.ServiceUnknown"


class MockError(Exception):
    """Gerçek serviste D-Bus hatası olarak dönecek durum. `name` D-Bus hata adıdır."""

    def __init__(self, name: str, message: str = "") -> None:
        super().__init__(message or name)
        self.name = name
        self.message = message or name


@dataclass(frozen=True)
class Scenario:
    title: str
    fault: Optional[str]                 # başlangıçtaki arızalı katman
    fixes_at: Optional[str] = None       # hangi onarım adımı sorunu çözer
    breaks_at: Optional[str] = None      # hangi adım ağı bozar (geri alma senaryosu)
    authorized: bool = True              # polkit yetkisi var mı
    available: bool = True               # servis çalışıyor mu


SCENARIOS: Dict[str, Scenario] = {
    "healthy": Scenario("Sağlıklı ağ", None),
    "dns": Scenario("DNS arızası — DNS yenileme çözer", c.LAYER_DNS, c.STEP_DNS_RELOAD),
    "link": Scenario("Bağlantı koptu — yeniden bağlanma çözer", c.LAYER_LINK, c.STEP_REACTIVATE),
    "ip": Scenario("DHCP/IP arızası — yeniden bağlanma çözer", c.LAYER_IP, c.STEP_REACTIVATE),
    "gateway": Scenario("Ağ geçidi arızası — NM yeniden başlatma (onaylı) çözer",
                        c.LAYER_GATEWAY, c.STEP_NM_RESTART),
    "internet": Scenario("İnternet çıkışı yok — hiçbir adım çözmez", c.LAYER_INTERNET, None),
    "unfixable": Scenario("DNS tamamen engelli — onarım başarısız", c.LAYER_DNS, None),
    "rollback": Scenario("Onarım ağı bozar — geri alma", c.LAYER_DNS, None, c.STEP_REACTIVATE),
    "not_authorized": Scenario("polkit yetkisi yok", c.LAYER_DNS, c.STEP_DNS_RELOAD,
                               authorized=False),
    "service_down": Scenario("Servis çalışmıyor", None, available=False),
}

DETAIL_OK = {
    c.LAYER_LINK: "enp0s3 bağlı (kablolu)",
    c.LAYER_IP: "10.0.2.15/24, DHCP kirası geçerli",
    c.LAYER_GATEWAY: "10.0.2.2 yanıt verdi (2 ms)",
    c.LAYER_DNS: "pardus.org.tr çözümlendi (18 ms)",
    c.LAYER_INTERNET: "1.1.1.1:443 TCP bağlantısı kuruldu",
}
DETAIL_FAIL = {
    c.LAYER_LINK: "enp0s3: bağlantı yok (NetworkManager: disconnected)",
    c.LAYER_IP: "IPv4 adresi yok, DHCP 3 denemede yanıt vermedi",
    c.LAYER_GATEWAY: "10.0.2.2 yanıt vermedi (ICMP ve TCP/53)",
    c.LAYER_DNS: "10.0.2.3 yanıt vermedi (2 sn zaman aşımı)",
    c.LAYER_INTERNET: "1.1.1.1:443 ve 9.9.9.9:443 bağlantısı kurulamadı",
}


def build_report(fault: Optional[str], duration_ms: int = 0) -> c.DiagnosisReport:
    layers: List[c.LayerResult] = []
    seen_fault = False
    for layer in c.LAYERS:
        if seen_fault:
            layers.append(c.LayerResult(layer, c.LAYER_SKIPPED, "", 0))
        elif layer == fault:
            seen_fault = True
            layers.append(c.LayerResult(layer, c.LAYER_FAIL, DETAIL_FAIL[layer], 2000))
        else:
            layers.append(c.LayerResult(layer, c.LAYER_OK, DETAIL_OK[layer], 5))
    return c.DiagnosisReport(
        timestamp=now_iso(),
        overall=c.OVERALL_FAULT if fault else c.OVERALL_OK,
        failed_layer=fault,
        duration_ms=duration_ms or sum(item.duration_ms for item in layers),
        layers=layers,
    )


@dataclass
class _Repair:
    id: str
    started: float
    original_fault: Optional[str]
    index: int = 0
    cancel_requested: bool = False
    pending_confirm: Optional[str] = None
    confirmed: Dict[str, bool] = field(default_factory=dict)
    steps: List[Dict[str, Any]] = field(default_factory=list)
    step_started: float = 0.0


Schedule = Callable[[int, Callable[[], None]], None]


class MockEngine:
    def __init__(
        self,
        schedule: Schedule,
        on_status: Callable[[c.DiagnosisReport], None],
        on_event: Callable[[str, Dict[str, Any]], None],
        scenario: str = "healthy",
        step_ms: int = 900,
        diag_ms: int = 400,
        confirm_timeout_ms: int = 60_000,
    ) -> None:
        self._schedule = schedule
        self._on_status = on_status
        self._on_event = on_event
        self.step_ms = step_ms
        self.diag_ms = diag_ms
        # Gerçek servis gibi: onay bu süre içinde gelmezse onarım "declined" ile biter.
        self.confirm_timeout_ms = confirm_timeout_ms
        self._counter = 0
        self._repair: Optional[_Repair] = None
        self.scenario_name = "healthy"
        self.scenario = SCENARIOS["healthy"]
        self.fault: Optional[str] = None
        self.last_report: Optional[c.DiagnosisReport] = None
        self.set_scenario(scenario, emit=False)

    # --- durum ---------------------------------------------------------------
    @property
    def available(self) -> bool:
        return self.scenario.available

    @property
    def repair_running(self) -> bool:
        return self._repair is not None

    def set_scenario(self, name: str, emit: bool = True) -> None:
        """Arıza enjeksiyonunun karşılığı: senaryoyu değiştirir."""
        if name not in SCENARIOS:
            raise KeyError(name)
        self.scenario_name = name
        self.scenario = SCENARIOS[name]
        self.fault = self.scenario.fault
        self._repair = None
        if emit and self.available:
            self._schedule(self.diag_ms, self._periodic)

    def _require_available(self) -> None:
        if not self.available:
            raise MockError(DBUS_SERVICE_UNKNOWN, "Servis çalışmıyor")

    def _periodic(self) -> None:
        if self.available:
            self.last_report = build_report(self.fault)
            self._on_status(self.last_report)

    def tick(self) -> None:
        """Periyodik teşhis (gerçek serviste ~2 sn'de bir)."""
        self._periodic()

    def diagnose(self, callback: Callable[[c.DiagnosisReport], None]) -> None:
        self._require_available()

        def done() -> None:
            self.last_report = build_report(self.fault, self.diag_ms)
            callback(self.last_report)
            self._on_status(self.last_report)

        self._schedule(self.diag_ms, done)

    # --- onarım --------------------------------------------------------------
    def _emit(self, payload: Dict[str, Any]) -> None:
        assert self._repair is not None
        payload = dict(payload)
        payload.setdefault("ts", now_iso())
        self._on_event(self._repair.id, payload)

    def start_repair(self) -> str:
        self._require_available()
        if self._repair is not None:
            raise MockError(c.ERR_BUSY, "Zaten bir onarım sürüyor")
        if not self.scenario.authorized:
            raise MockError(c.ERR_NOT_AUTHORIZED, "polkit: yetki reddedildi")
        self._counter += 1
        self._repair = _Repair(id="r%d" % self._counter, started=time.monotonic(),
                               original_fault=self.fault)
        self._emit({"type": c.EV_STARTED, "initial_report": _as_dict(build_report(self.fault))})
        self._schedule(150, self._next_step)
        return self._repair.id

    def _check_id(self, repair_id: str) -> _Repair:
        if self._repair is None or self._repair.id != repair_id:
            raise MockError(c.ERR_UNKNOWN_REPAIR, "Bilinmeyen onarım: %s" % repair_id)
        return self._repair

    def _next_step(self) -> None:
        r = self._repair
        if r is None:
            return
        if r.cancel_requested:
            self._rollback("cancelled")
            return
        if r.index >= len(c.REPAIR_STEPS):
            self._finish(c.OUTCOME_NOT_FIXED, "Tüm adımlar denendi, sorun sürüyor")
            return
        step = c.REPAIR_STEPS[r.index]
        if step in c.STEPS_REQUIRING_CONFIRMATION and not r.confirmed.get(step):
            r.pending_confirm = step
            self._emit({"type": c.EV_CONFIRMATION_REQUIRED, "step": step})
            self._schedule(self.confirm_timeout_ms, lambda: self._confirm_timed_out(r, step))
            return
        r.step_started = time.monotonic()
        self._emit({"type": c.EV_STEP_STARTED, "step": step})
        self._schedule(self.step_ms, lambda: self._finish_step(step))

    def _finish_step(self, step: str) -> None:
        r = self._repair
        if r is None:
            return
        duration = int((time.monotonic() - r.step_started) * 1000)
        if self.scenario.breaks_at == step:
            self.fault = c.LAYER_LINK
            self._step_done(step, c.STEP_RESULT_FAIL, duration, "Adım bağlantıyı tamamen kopardı")
            self._rollback("worse")
            return
        if self.scenario.fixes_at == step:
            self.fault = None
            self._step_done(step, c.STEP_RESULT_OK, duration, "Sorun çözüldü")
            self._finish(c.OUTCOME_FIXED, "")
            return
        self._step_done(step, c.STEP_RESULT_FAIL, duration, "Sorun sürüyor")
        r.index += 1
        self._schedule(150, self._next_step)

    def _step_done(self, step: str, result: str, duration: int, message: str) -> None:
        assert self._repair is not None
        self._repair.steps.append({"step": step, "result": result, "duration_ms": duration})
        self._emit({
            "type": c.EV_STEP_FINISHED, "step": step, "result": result,
            "duration_ms": duration, "message": message,
            "report": _as_dict(build_report(self.fault)),
        })

    def confirm(self, repair_id: str, approved: bool) -> None:
        r = self._check_id(repair_id)
        step = r.pending_confirm
        if step is None:
            return
        r.pending_confirm = None
        if not approved:
            r.steps.append({"step": step, "result": c.STEP_RESULT_SKIPPED, "duration_ms": 0})
            self._schedule(0, lambda: self._finish(
                c.OUTCOME_DECLINED, "Kullanıcı son çare adımını onaylamadı"))
            return
        r.confirmed[step] = True
        self._schedule(0, self._next_step)

    def _confirm_timed_out(self, r: _Repair, step: str) -> None:
        # Bu arada cevap geldiyse, iptal edildiyse ya da yeni onarım başladıysa bir şey yapma.
        if self._repair is not r or r.pending_confirm != step:
            return
        r.pending_confirm = None
        r.steps.append({"step": step, "result": c.STEP_RESULT_SKIPPED, "duration_ms": 0})
        self._finish(c.OUTCOME_DECLINED, "Kullanıcı son çare adımını onaylamadı")

    def cancel(self, repair_id: str) -> None:
        r = self._check_id(repair_id)
        if r.cancel_requested:
            return
        r.cancel_requested = True
        if r.pending_confirm is not None:
            r.pending_confirm = None
            self._schedule(0, lambda: self._rollback("cancelled"))
        # aksi halde çalışan adım bitince _next_step iptali görür

    def _rollback(self, reason: str) -> None:
        r = self._repair
        if r is None:
            return
        self._emit({"type": c.EV_ROLLBACK_STARTED, "reason": reason})

        def done() -> None:
            self.fault = r.original_fault
            outcome = c.OUTCOME_CANCELLED if reason == "cancelled" else c.OUTCOME_ROLLED_BACK
            self._finish(outcome, "Önceki bağlantı ve DNS ayarı geri yüklendi")

        self._schedule(self.step_ms, done)

    def _finish(self, outcome: str, message: str) -> None:
        r = self._repair
        if r is None:
            return
        report = build_report(self.fault)
        self._emit({
            "type": c.EV_FINISHED, "outcome": outcome,
            "duration_ms": int((time.monotonic() - r.started) * 1000),
            "steps": r.steps, "final_report": _as_dict(report), "message": message,
        })
        self._repair = None
        self.last_report = report
        self._on_status(report)


def _as_dict(report: c.DiagnosisReport) -> Dict[str, Any]:
    from dataclasses import asdict
    return asdict(report)
