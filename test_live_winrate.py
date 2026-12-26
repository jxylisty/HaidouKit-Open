#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import live_winrate as lw


def _sample_allgamedata(game_time=500.0, my_items=None, en_items=None, my_lv=10, en_lv=10,
                        my_k=10, en_k=10, events=None):
    my_items = my_items or []
    en_items = en_items or []
    players = []
    for i in range(5):
        players.append({
            "riotId": f"Me{i}#CN1" if i == 0 else f"Ally{i}#CN1",
            "team": "ORDER",
            "level": my_lv,
            "isDead": False,
            "scores": {"kills": my_k // 5, "deaths": en_k // 5, "assists": 2},
            "items": my_items if i == 0 else [],
        })
        players.append({
            "riotId": f"Enemy{i}#CN1",
            "team": "CHAOS",
            "level": en_lv,
            "isDead": False,
            "scores": {"kills": en_k // 5, "deaths": my_k // 5, "assists": 2},
            "items": en_items if i == 0 else [],
        })
    return {
        "activePlayer": {"riotId": "Me0#CN1"},
        "allPlayers": players,
        "gameData": {"gameTime": game_time, "gameMode": "ARAM"},
        "events": {"Events": events or []},
    }


def test_parse_diffs_and_turrets():
    prices = {3032: 3000, 6333: 3200, 3153: 3200}
    raw = _sample_allgamedata(
        game_time=500.0,
        my_items=[{"itemID": 3032, "count": 1}],
        en_items=[{"itemID": 3032, "count": 1}, {"itemID": 6333, "count": 1}, {"itemID": 3153, "count": 1}],
        my_lv=9,
        en_lv=11,
        my_k=5,
        en_k=20,
        events=[{"EventName": "TurretKilled", "TurretName": "Turret_T100_L1_P1_ID", "KillerName": "Enemy0#CN1"}],
    )
    st = lw.parse_allgamedata(raw, item_prices=prices)
    assert st["myTeam"] == "ORDER"
    assert st["goldDiff"] == -6400
    assert st["levelDiff"] == -2.0
    assert st["killDiff"] == -15
    assert st["turretDiff"] == -1


def test_ff8_verdict_when_heavily_behind_after_8min():
    prices = {3032: 3000}
    raw = _sample_allgamedata(
        game_time=490.0,
        my_items=[],
        en_items=[{"itemID": 3032, "count": 3}],
        my_lv=8,
        en_lv=11,
        my_k=5,
        en_k=25,
        events=[{"EventName": "TurretKilled", "TurretName": "Turret_T100_L1_P1_ID", "KillerName": "Enemy0#CN1"}],
    )
    st = lw.parse_allgamedata(raw, item_prices=prices)
    res = lw.estimate_live_winrate(st, prior_winrate=0.48, my_augment_deltas=[-0.02])
    assert res["ff8Ready"] is True
    assert res["shouldFF8"] is True
    assert res["verdict"] == "ff8"
    assert res["winRate"] < 0.28


def test_waiting_before_8min():
    raw = _sample_allgamedata(game_time=240.0, my_items=[], en_items=[], my_lv=6, en_lv=6)
    st = lw.parse_allgamedata(raw, item_prices={})
    res = lw.estimate_live_winrate(st, prior_winrate=0.50)
    assert res["ff8Ready"] is False
    assert res["shouldFF8"] is False
    assert res["verdict"] == "waiting"
    assert res["secondsToFF8"] == 240
    assert 0.49 <= res["winRate"] <= 0.51


def test_winning_verdict_and_aug_clamp():
    prices = {3032: 3000}
    raw = _sample_allgamedata(
        game_time=600.0,
        my_items=[{"itemID": 3032, "count": 2}],
        en_items=[],
        my_lv=12,
        en_lv=10,
        my_k=25,
        en_k=10,
        events=[{"EventName": "TurretKilled", "TurretName": "Turret_T200_L1_P1_ID", "KillerName": "Me0#CN1"}],
    )
    st = lw.parse_allgamedata(raw, item_prices=prices)
    res = lw.estimate_live_winrate(st, prior_winrate=0.55, my_augment_deltas=[0.50, 0.50])
    assert res["verdict"] == "winning"
    assert res["breakdown"]["myAugLogit"] == lw.MAX_MY_AUG_LOGIT
    assert res["winRate"] > 0.70


def test_load_item_prices_finds_local_metadata():
    prices = lw.load_item_prices()
    assert isinstance(prices, dict)
    assert prices.get(3032, 0) > 0


def test_solo_custom_game_does_not_inflate_level_diff():
    raw = {
        "activePlayer": {"riotId": "Me#CN1"},
        "allPlayers": [
            {"riotId": "Me#CN1", "team": "CHAOS", "level": 3, "isDead": False, "scores": {}, "items": []},
        ],
        "gameData": {"gameTime": 20.0, "gameMode": "KIWI"},
        "events": {"Events": []},
    }
    st = lw.parse_allgamedata(raw, item_prices={})
    assert st["levelDiff"] == 0.0
    res = lw.estimate_live_winrate(st, prior_winrate=0.50)
    assert res["winRate"] == 0.50


def test_unspent_gold_prevents_false_ff8():
    prices = {3032: 3000}
    raw = _sample_allgamedata(
        game_time=500.0,
        my_items=[],
        en_items=[{"itemID": 3032, "count": 1}],
        my_lv=10,
        en_lv=10,
        my_k=10,
        en_k=10,
    )
    raw["activePlayer"]["currentGold"] = 3800.0
    st = lw.parse_allgamedata(raw, item_prices=prices)
    assert st["goldDiff"] == -3000
    assert st["myUnspentGold"] == 3800
    assert st["effectiveGoldDiff"] == -150
    res = lw.estimate_live_winrate(st, prior_winrate=0.50)
    assert res["shouldFF8"] is False
    assert 0.48 <= res["winRate"] <= 0.51


def test_inhib_ace_and_recent_kill_momentum():
    raw = _sample_allgamedata(
        game_time=600.0,
        my_items=[],
        en_items=[],
        my_lv=11,
        en_lv=11,
        my_k=15,
        en_k=15,
        events=[
            {"EventName": "InhibKilled", "InhibName": "Barracks_T200_L1", "KillerName": "Me0#CN1"},
            {"EventName": "Ace", "AcingTeam": "ORDER"},
            {"EventName": "ChampionKill", "EventTime": 560.0, "KillerName": "Me0#CN1"},
            {"EventName": "ChampionKill", "EventTime": 580.0, "KillerName": "Ally1#CN1"},
            {"EventName": "ChampionKill", "EventTime": 100.0, "KillerName": "Enemy0#CN1"},  # 超过 120s 窗口不计
        ],
    )
    st = lw.parse_allgamedata(raw, item_prices={})
    assert st["inhibDiff"] == 1
    assert st["aceDiff"] == 1
    assert st["recentKillDiff"] == 2
    res = lw.estimate_live_winrate(st, prior_winrate=0.50)
    assert res["breakdown"]["inhibLogit"] == lw.W_INHIB
    assert res["breakdown"]["aceLogit"] == lw.W_ACE
    assert res["breakdown"]["momentumLogit"] == 2 * lw.W_RECENT_KILL
    assert res["winRate"] > 0.65
