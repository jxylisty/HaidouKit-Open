import time
from types import SimpleNamespace

import pytest

import automation


@pytest.fixture
def lcu(monkeypatch):
    client = SimpleNamespace(
        phase="InProgress", connected=True, game_id=71, report_id=None,
        session_phase=None, phase_after_report=None, now=100, reconnects=[],
    )
    monkeypatch.setattr(automation, "_load_cfg", lambda: {
        "enabled": True, "auto_reconnect": True, "auto_honor": False,
    })
    monkeypatch.setattr(automation, "time", SimpleNamespace(
        time=lambda: client.now, monotonic=lambda: client.now, strftime=time.strftime,
    ))
    monkeypatch.setattr(automation.core, "find_lcu", lambda: (1234, "test") if client.connected else None)

    def request(_port, _token, path, method="GET", **kwargs):
        if path == "/lol-gameflow/v1/gameflow-phase":
            return True, client.phase, 200
        if path == "/lol-gameflow/v1/session":
            return True, {
                "phase": client.session_phase or client.phase,
                "gameData": {"gameId": client.game_id},
            }, 200
        if path == "/lol-end-of-game/v1/eog-stats-block":
            if client.phase_after_report is not None:
                client.phase = client.phase_after_report
            return (False, None, 404) if client.report_id is None else (True, {"gameId": client.report_id}, 200)
        if path == "/lol-gameflow/v1/reconnect" and method == "POST":
            client.reconnects.append(client.game_id)
            return True, None, 204
        raise AssertionError(f"Unplanned LCU call: {method} {path}")

    monkeypatch.setattr(automation, "_req", request)
    engine = automation.Automation()

    def tick(phase, seconds=0):
        client.phase = phase
        client.now += seconds
        engine._tick()

    client.tick = tick
    return client


@pytest.mark.parametrize("end_phase", ["WaitingForStats", "PreEndOfGame", "EndOfGame", "TerminatedInError"])
def test_finished_game_stays_blocked_after_leaving_postgame(lcu, end_phase):
    lcu.tick("InProgress")
    lcu.tick(end_phase)
    lcu.tick("Lobby")
    lcu.connected = False
    lcu.tick("None")
    lcu.connected = True
    lcu.tick("Reconnect")
    lcu.tick("Reconnect", 9)
    assert lcu.reconnects == []


def test_new_game_can_reconnect_after_existing_delay_once(lcu):
    lcu.tick("EndOfGame")
    lcu.report_id = "71"  # 上局结算记录可能仍在客户端内。
    lcu.game_id = 72
    lcu.tick("GameStart")
    lcu.tick("InProgress")
    lcu.tick("Reconnect")
    lcu.tick("Reconnect", 7)
    assert lcu.reconnects == []
    lcu.tick("Reconnect", 1)
    lcu.tick("Reconnect", 12)
    assert lcu.reconnects == [72]
    lcu.tick("InProgress")
    lcu.tick("Reconnect")
    lcu.tick("Reconnect", 8)
    assert lcu.reconnects == [72, 72]


def test_matching_end_report_blocks_reconnect_even_if_finish_phase_was_missed(lcu):
    lcu.tick("InProgress")
    lcu.tick("Reconnect")
    lcu.report_id = "71"
    lcu.tick("Reconnect", 8)
    lcu.report_id = None
    lcu.tick("Reconnect", 12)
    assert lcu.reconnects == []


def test_fresh_session_that_has_already_ended_blocks_reconnect(lcu):
    lcu.tick("Reconnect")
    lcu.session_phase = "EndOfGame"
    lcu.tick("Reconnect", 8)
    assert lcu.reconnects == []


def test_reconnect_requires_a_valid_game_id(lcu):
    lcu.game_id = 0
    lcu.tick("Reconnect")
    lcu.tick("Reconnect", 8)
    assert lcu.reconnects == []


def test_reconnect_request_is_cancelled_if_phase_changes_during_validation(lcu):
    lcu.tick("Reconnect")
    lcu.phase_after_report = "PreEndOfGame"
    lcu.tick("Reconnect", 8)
    assert lcu.reconnects == []
