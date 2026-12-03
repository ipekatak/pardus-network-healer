"""Hata enjeksiyonu betiği — ağa dokunmadan yapı denetimi."""

import dataclasses
import importlib.util
import ipaddress
import sys
from pathlib import Path

import pytest

from network_healer.common import contract as c
from network_healer.diagnosis import engine

SPEC = importlib.util.spec_from_file_location(
    "inject", Path(__file__).resolve().parents[1] / "scripts" / "inject" / "inject.py")
inject = importlib.util.module_from_spec(SPEC)
sys.modules["inject"] = inject  # @dataclass, modülü sys.modules'ta arar
SPEC.loader.exec_module(inject)


def test_every_fault_targets_a_contract_layer_and_step():
    for name, fault in inject.FAULTS.items():
        assert fault.layer in c.LAYERS, name
        assert fault.fixable_by is None or fault.fixable_by in c.REPAIR_STEPS, name


def test_every_layer_has_a_fault():
    assert {f.layer for f in inject.FAULTS.values()} == set(c.LAYERS)


def test_list_needs_no_root(capsys):
    assert inject.main(["list"]) == 0
    assert "dns-block" in capsys.readouterr().out


def test_break_refuses_without_root(monkeypatch):
    monkeypatch.setattr(inject.os, "geteuid", lambda: 1000, raising=False)
    with pytest.raises(SystemExit) as exc:
        inject.main(["break", "dns"])
    assert "root" in str(exc.value)


def test_dns_blackhole_never_leaves_the_machine():
    # Dış adresi bazı modemler yanıtlıyor; loopback'e giden sorguya kimse araya giremez.
    assert ipaddress.ip_address(inject.BLACKHOLE_DNS).is_loopback


def test_dns_precheck_passes_when_blackhole_is_silent(monkeypatch):
    monkeypatch.setattr(engine, "_dns_query", lambda server, name, timeout: None)
    assert inject.FAULTS["dns"].precheck() is None


def test_break_dns_changes_nothing_when_blackhole_answers(monkeypatch, tmp_path):
    def must_not_run(*_args):
        raise AssertionError("ön denetim başarısızken ağa dokunuldu")

    monkeypatch.setattr(inject, "LOG_PATH", tmp_path / "inject.jsonl")
    monkeypatch.setattr(engine, "_dns_query", lambda server, name, timeout: 0)  # NOERROR
    monkeypatch.setattr(inject, "require_vm", lambda force: None)
    monkeypatch.setattr(inject, "capture_state", must_not_run)
    monkeypatch.setitem(inject.FAULTS, "dns",
                        dataclasses.replace(inject.FAULTS["dns"], do_break=must_not_run))
    with pytest.raises(SystemExit) as exc:
        inject.main(["break", "dns"])
    assert "Arıza oluşturulamaz" in str(exc.value)
    assert inject.BLACKHOLE_DNS in str(exc.value)
    assert not (tmp_path / "inject.jsonl").exists()  # enjeksiyon olmadı -> ölçüme satır girmez
