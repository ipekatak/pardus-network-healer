import json

import pytest

from network_healer.common import contract as c
from network_healer.mock.engine import MockEngine, MockError, SCENARIOS, build_report


def test_report_roundtrip():
    report = build_report(c.LAYER_DNS)
    again = c.DiagnosisReport.from_json(report.to_json())
    assert again.failed_layer == c.LAYER_DNS
    assert [l.id for l in again.layers] == c.LAYERS
    assert again.layer(c.LAYER_INTERNET).status == c.LAYER_SKIPPED


def test_invalid_report_rejected():
    with pytest.raises(c.ContractError):
        c.DiagnosisReport.from_json('{"overall": "fault", "failed_layer": null, "timestamp": "x", "layers": []}')
    with pytest.raises(c.ContractError):
        c.DiagnosisReport.from_json("not json")


def test_parse_event_validates_steps():
    assert c.parse_event(json.dumps({"type": c.EV_STEP_STARTED, "step": c.STEP_DNS_RELOAD}))
    with pytest.raises(c.ContractError):
        c.parse_event(json.dumps({"type": c.EV_STEP_STARTED, "step": "rm_rf"}))
    with pytest.raises(c.ContractError):
        c.parse_event(json.dumps({"type": c.EV_FINISHED, "outcome": "harika"}))


class SyncEngine:
    """Zamanlayıcıyı hemen çalıştıran test düzeneği."""

    def __init__(self, scenario):
        self.queue = []
        self.later = []  # onay zaman aşımı: yalnızca fire_timeouts() ile çalışır
        self.events = []
        self.engine = MockEngine(self._schedule, lambda r: None,
                                 lambda rid, ev: self.events.append(c.parse_event(json.dumps(ev))),
                                 scenario=scenario)

    def _schedule(self, ms, fn):
        (self.later if ms >= self.engine.confirm_timeout_ms else self.queue).append(fn)

    def run(self):
        while self.queue:
            self.queue.pop(0)()

    def fire_timeouts(self):
        later, self.later = self.later, []
        for fn in later:
            fn()
        self.run()

    def finished(self):
        return [e for e in self.events if e["type"] == c.EV_FINISHED]


@pytest.mark.parametrize("scenario,expected", [
    ("dns", c.OUTCOME_FIXED),
    ("link", c.OUTCOME_FIXED),
    ("rollback", c.OUTCOME_ROLLED_BACK),
])
def test_engine_outcomes_without_confirmation(scenario, expected):
    s = SyncEngine(scenario)
    s.engine.start_repair()
    s.run()
    assert s.finished()[-1]["outcome"] == expected


def test_engine_requires_confirmation_for_nm_restart():
    s = SyncEngine("gateway")
    rid = s.engine.start_repair()
    s.run()
    assert s.events[-1]["type"] == c.EV_CONFIRMATION_REQUIRED
    assert not any(e.get("step") == c.STEP_NM_RESTART and e["type"] == c.EV_STEP_STARTED
                   for e in s.events)
    s.engine.confirm(rid, True)
    s.run()
    assert s.finished()[-1]["outcome"] == c.OUTCOME_FIXED


def test_engine_confirmation_timeout_declines():
    s = SyncEngine("gateway")
    s.engine.start_repair()
    s.run()
    assert s.events[-1]["type"] == c.EV_CONFIRMATION_REQUIRED
    assert not s.finished()
    s.fire_timeouts()
    fin = s.finished()
    assert len(fin) == 1
    assert fin[0]["outcome"] == c.OUTCOME_DECLINED
    assert fin[0]["steps"][-1] == {"step": c.STEP_NM_RESTART, "result": c.STEP_RESULT_SKIPPED,
                                   "duration_ms": 0}
    assert not s.engine.repair_running


def test_engine_confirmation_timeout_ignored_after_answer():
    s = SyncEngine("gateway")
    rid = s.engine.start_repair()
    s.run()
    s.engine.confirm(rid, True)
    s.run()
    s.fire_timeouts()  # süre sonradan dolsa da ikinci bir "finished" gelmemeli
    assert [f["outcome"] for f in s.finished()] == [c.OUTCOME_FIXED]


def test_engine_fixed_always_has_healthy_final_report():
    for name, sc in SCENARIOS.items():
        if not sc.available or not sc.authorized:
            continue
        s = SyncEngine(name)
        if s.engine.fault is None:
            continue
        rid = s.engine.start_repair()
        s.run()
        if s.engine.repair_running:
            s.engine.confirm(rid, True)
            s.run()
        fin = s.finished()[-1]
        if fin["outcome"] == c.OUTCOME_FIXED:
            assert fin["final_report"]["overall"] == c.OVERALL_OK
        else:
            assert fin["final_report"]["overall"] != c.OVERALL_OK


def test_engine_errors():
    s = SyncEngine("not_authorized")
    with pytest.raises(MockError) as e:
        s.engine.start_repair()
    assert e.value.name == c.ERR_NOT_AUTHORIZED
    s = SyncEngine("dns")
    s.engine.start_repair()
    with pytest.raises(MockError) as e:
        s.engine.start_repair()
    assert e.value.name == c.ERR_BUSY


def test_cancel_during_confirmation_rolls_back():
    s = SyncEngine("unfixable")
    rid = s.engine.start_repair()
    s.run()
    s.engine.cancel(rid)
    s.run()
    assert s.finished()[-1]["outcome"] == c.OUTCOME_CANCELLED
    assert any(e["type"] == c.EV_ROLLBACK_STARTED for e in s.events)
