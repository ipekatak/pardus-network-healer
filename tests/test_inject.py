"""Hata enjeksiyonu betiği — ağa dokunmadan yapı denetimi."""

import importlib.util
import sys
from pathlib import Path

import pytest

from network_healer.common import contract as c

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
