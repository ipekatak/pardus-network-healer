import json

import pytest

from network_healer.common import contract as c
from network_healer.common.eventlog import EventLog
from network_healer.gui import texts as T
from network_healer.gui.backend.mock import MockBackend
from network_healer.gui.main_window import MainWindow

from .conftest import wait_until


@pytest.fixture
def make_window(qapp, tmp_path):
    windows = []

    def make(scenario, **backend_kwargs):
        log_path = tmp_path / ("gui-%s.jsonl" % scenario)
        backend = MockBackend(scenario=scenario, step_ms=10, diag_ms=5, poll_ms=60_000,
                              **backend_kwargs)
        win = MainWindow(backend, EventLog("gui", log_path))
        win.log_path = log_path
        win.show()
        backend.start()
        windows.append(win)
        return win

    yield make
    for w in windows:
        if w.repair_dialog is not None:
            w.repair_dialog.outcome = w.repair_dialog.outcome or "x"
            w.repair_dialog.accept()
        w.close()


def events(win):
    return [json.loads(line)["event"] for line in win.log_path.read_text().splitlines()]


def test_healthy_disables_repair(make_window):
    win = make_window("healthy")
    wait_until(lambda: win.report is not None)
    assert win.banner_title.text() == T.STATUS_OK_TITLE
    assert not win.repair_btn.isEnabled()
    assert "healthy_shown" in events(win)


def test_fault_shown_and_logged(make_window):
    win = make_window("dns")
    wait_until(lambda: win.report is not None)
    assert win.banner_title.text() == T.FAULT_TITLES[c.LAYER_DNS]
    assert win.rows[c.LAYER_DNS].state.text() == T.LAYER_STATUS[c.LAYER_FAIL]
    assert win.repair_btn.isEnabled()
    assert "fault_shown" in events(win)


def test_repair_fixed(make_window):
    win = make_window("dns")
    wait_until(lambda: win.report is not None)
    win.repair_btn.click()
    dlg = win.repair_dialog
    assert dlg.windowTitle() == dlg.title_label.text() == T.REPAIR_TITLE
    wait_until(lambda: dlg.outcome is not None)
    assert dlg.outcome == c.OUTCOME_FIXED
    assert dlg.windowTitle() == dlg.title_label.text() == T.REPAIR_TITLE_DONE
    assert dlg.result_title.text() == T.RESULT_TITLES[c.OUTCOME_FIXED]
    assert dlg.rows[c.STEP_NM_RESTART].state.text() == T.STEP_STATE_NOT_NEEDED
    dlg.close_btn.click()
    wait_until(lambda: win.report.overall == c.OVERALL_OK)
    ev = events(win)
    assert ev.index("repair_clicked") < ev.index("repair_result_shown")


def test_confirmation_cancel_is_default_and_declines(make_window):
    win = make_window("gateway")
    wait_until(lambda: win.report is not None)
    win.open_repair()
    dlg = win.repair_dialog
    wait_until(lambda: dlg.confirm_box is not None)
    box = dlg.confirm_box
    assert box.defaultButton().text() == T.CONFIRM_NM_NO
    box.defaultButton().click()
    wait_until(lambda: dlg.outcome is not None)
    assert dlg.outcome == c.OUTCOME_DECLINED


def test_confirmation_approved_fixes(make_window):
    win = make_window("gateway")
    wait_until(lambda: win.report is not None)
    win.open_repair()
    dlg = win.repair_dialog
    wait_until(lambda: dlg.confirm_box is not None)
    [b for b in dlg.confirm_box.buttons() if b.text() == T.CONFIRM_NM_YES][0].click()
    wait_until(lambda: dlg.outcome is not None)
    assert dlg.outcome == c.OUTCOME_FIXED


def test_confirmation_timeout_is_not_logged_as_answer(make_window):
    # Servis onay süresi dolunca kendisi "declined" ile bitirir; kullanıcı hiçbir
    # düğmeye basmadığı için arayüz cevap yazmamalı ve servise Confirm göndermemeli.
    win = make_window("gateway", confirm_timeout_ms=200)
    wait_until(lambda: win.report is not None)
    win.open_repair()
    dlg = win.repair_dialog
    confirms = []
    orig_confirm = dlg.backend.confirm
    dlg.backend.confirm = lambda approved: (confirms.append(approved), orig_confirm(approved))
    wait_until(lambda: dlg.confirm_box is not None)
    box = dlg.confirm_box
    wait_until(lambda: dlg.outcome is not None)
    assert dlg.outcome == c.OUTCOME_DECLINED
    assert dlg.confirm_box is None and not box.isVisible()
    assert confirms == []
    ev = events(win)
    assert "confirmation_shown" in ev
    assert "confirmation_answered" not in ev
    assert "backend_error" not in ev
    assert ev[-1] == "repair_result_shown"


def test_unfixable_never_says_success(make_window):
    win = make_window("unfixable")
    wait_until(lambda: win.report is not None)
    win.open_repair()
    dlg = win.repair_dialog
    wait_until(lambda: dlg.confirm_box is not None)
    [b for b in dlg.confirm_box.buttons() if b.text() == T.CONFIRM_NM_YES][0].click()
    wait_until(lambda: dlg.outcome is not None)
    assert dlg.outcome == c.OUTCOME_NOT_FIXED
    assert dlg.result_title.text() != T.RESULT_TITLES[c.OUTCOME_FIXED]


def test_not_authorized(make_window):
    win = make_window("not_authorized")
    wait_until(lambda: win.report is not None)
    win.open_repair()
    wait_until(lambda: win.repair_dialog.outcome is not None)
    assert win.repair_dialog.outcome == c.OUTCOME_NOT_AUTHORIZED


def test_cancel_rolls_back(make_window):
    win = make_window("unfixable")
    wait_until(lambda: win.report is not None)
    win.open_repair()
    dlg = win.repair_dialog
    wait_until(lambda: dlg.confirm_box is not None)
    dlg.confirm_box.done(0)  # onay penceresini kapat → declined; iptali ayrı sına
    wait_until(lambda: dlg.outcome is not None)

    win2 = make_window("rollback")
    wait_until(lambda: win2.report is not None)
    win2.open_repair()
    dlg2 = win2.repair_dialog
    dlg2.request_cancel()
    box = dlg2.cancel_box
    assert box.defaultButton().text() == T.CONFIRM_CANCEL_NO
    [b for b in box.buttons() if b.text() == T.CONFIRM_CANCEL_YES][0].click()
    wait_until(lambda: dlg2.outcome is not None)
    assert dlg2.outcome in (c.OUTCOME_CANCELLED, c.OUTCOME_ROLLED_BACK)


def _open_cancel_until_confirmation(win):
    # "Durdurulsun mu?" açıkken onarım son adıma gelir; onay penceresi üstüne açılmamalı.
    win.open_repair()
    dlg = win.repair_dialog
    dlg.request_cancel()
    wait_until(lambda: dlg.rows[c.STEP_NM_RESTART].state.text() == T.STEP_STATE_WAITING)
    assert dlg.confirm_box is None
    return dlg


def test_confirmation_waits_while_cancel_question_open_then_continue(make_window):
    win = make_window("gateway")
    wait_until(lambda: win.report is not None)
    dlg = _open_cancel_until_confirmation(win)
    [b for b in dlg.cancel_box.buttons() if b.text() == T.CONFIRM_CANCEL_NO][0].click()
    wait_until(lambda: dlg.confirm_box is not None)
    [b for b in dlg.confirm_box.buttons() if b.text() == T.CONFIRM_NM_YES][0].click()
    wait_until(lambda: dlg.outcome is not None)
    assert dlg.outcome == c.OUTCOME_FIXED


def test_confirmation_skipped_when_cancel_confirmed(make_window):
    win = make_window("gateway")
    wait_until(lambda: win.report is not None)
    dlg = _open_cancel_until_confirmation(win)
    [b for b in dlg.cancel_box.buttons() if b.text() == T.CONFIRM_CANCEL_YES][0].click()
    wait_until(lambda: dlg.outcome is not None)
    assert dlg.outcome == c.OUTCOME_CANCELLED
    assert "confirmation_shown" not in events(win)


def test_fixed_with_bad_final_report_is_downgraded(make_window):
    win = make_window("dns")
    wait_until(lambda: win.report is not None)
    win.open_repair()
    dlg = win.repair_dialog
    dlg.on_event({"type": c.EV_FINISHED, "outcome": c.OUTCOME_FIXED,
                  "final_report": {"overall": "fault", "failed_layer": "dns"}})
    assert dlg.outcome == c.OUTCOME_NOT_FIXED


def test_service_down(make_window):
    win = make_window("service_down")
    assert win.banner_title.text() == T.STATUS_SERVICE_DOWN_TITLE
    assert not win.repair_btn.isEnabled()
    assert not win.recheck_btn.isEnabled()
