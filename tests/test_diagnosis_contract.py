"""Teşhis motorunun çıktısı sözleşmeye uymalı (yoklamalar sahte)."""

from network_healer.common import contract as c
from network_healer.diagnosis.engine import run_diagnosis


def fake(results):
    return {layer: (lambda t, r=results.get(layer, (True, "ok")): r) for layer in c.LAYERS}


def test_all_ok():
    r = run_diagnosis(fake({}))
    assert r.overall == c.OVERALL_OK and r.failed_layer is None


def test_first_failure_wins_and_rest_skipped():
    r = run_diagnosis(fake({c.LAYER_GATEWAY: (False, "yanıt yok"), c.LAYER_DNS: (False, "x")}))
    assert r.failed_layer == c.LAYER_GATEWAY
    assert r.layer(c.LAYER_DNS).status == c.LAYER_SKIPPED
    c.DiagnosisReport.from_json(r.to_json())


def test_timeout_is_unknown():
    r = run_diagnosis(fake({c.LAYER_DNS: (None, "zaman aşımı")}))
    assert r.overall == c.OVERALL_UNKNOWN
    assert r.layer(c.LAYER_DNS).status == c.LAYER_UNKNOWN
