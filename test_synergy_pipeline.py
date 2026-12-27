#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
from unittest.mock import patch

import augment_overlay as AOV
import lcu_tools
import synergy_runtime as SYNR


def test_preprocessed_manifest_and_tags():
    manifest_path = os.path.join(os.path.dirname(__file__), "assets", "synergy_data", "manifest.json")
    assert os.path.isfile(manifest_path)
    with open(manifest_path, "r", encoding="utf-8") as f:
        m = json.load(f)
    assert m["heroCount"] == 173
    assert m["augmentItemLinks"] >= 300
    assert m["taggedAugmentCount"] >= 100
    assert m["derivedPairEdges"] > 10000

    yasuo = SYNR.hero_synergy(157)
    assert yasuo is not None
    assert yasuo["topBuilds"]
    assert yasuo["recommendedItems"]
    assert "3081" in yasuo["augmentItems"]


def test_enrich_augment_ranks_with_picked_synergy():
    rank_info = {
        "科学狂人": {"augmentId": 1053, "rank": 2, "score": 0.04, "winRate": 0.62, "deltaWinRate": 0.03, "pickRate": 0.08, "grade": "S", "source": "mayhem"},
        "普通卡": {"augmentId": 999999, "rank": 5, "score": 0.02, "winRate": 0.58, "deltaWinRate": -0.01, "pickRate": 0.05, "grade": "B", "source": "mayhem"},
    }
    enriched = SYNR.enrich_augment_ranks(157, rank_info, picked_augments=[1002])
    assert 0 < enriched["科学狂人"]["synergyBoost"] <= 0.012
    assert enriched["科学狂人"]["synergyReasons"]
    assert enriched["科学狂人"]["effectiveScore"] > enriched["科学狂人"]["score"]
    assert enriched["科学狂人"]["synergyKind"] == "derived"

    # 弱卡熔断：score <= -0.008 时保留文字协同提示但绝不加分
    weak_info = {
        "科学狂人": {"augmentId": 1053, "rank": 8, "score": -0.015, "winRate": 0.57, "deltaWinRate": -0.02, "pickRate": 0.04, "grade": "C", "source": "mayhem"},
    }
    enriched_weak = SYNR.enrich_augment_ranks(157, weak_info, picked_augments=[1002])
    assert enriched_weak["科学狂人"]["synergyReasons"]
    assert enriched_weak["科学狂人"]["synergyKind"] == "derived"
    assert enriched_weak["科学狂人"]["synergyBoost"] == 0.0
    assert enriched_weak["科学狂人"]["effectiveScore"] == -0.015


def test_build_item_set_blocks_and_lcu_put():
    blocks = SYNR.build_item_set_blocks(157, fallback_build={"starter": [1055], "boots": [3006]})
    assert blocks and len(blocks) >= 4
    types = [b["type"] for b in blocks]
    assert any("出门装备" in t for t in types)
    assert any("核心三件套" in t for t in types)
    assert any("高胜率单件" in t for t in types)
    assert any("海克斯联动" in t for t in types)

    captured = {}

    class _FakeCore:
        @staticmethod
        def find_lcu():
            return (12345, "token")

        @staticmethod
        def lcu_get(port, token, path, timeout=4.0):
            if path == "/lol-summoner/v1/current-summoner":
                return {"summonerId": 1001, "accountId": 2002}
            if "/item-sets/" in path:
                return {"accountId": 2002, "itemSets": []}
            return None

        @staticmethod
        def lcu_request(port, token, method, path, body=None, timeout=5.0):
            captured["method"] = method
            captured["body"] = body
            return (200, {"ok": True})

    with patch.object(lcu_tools, "_lcu_req", side_effect=lambda core, path, method="GET", body=None, timeout=4.0: (
        (True, {"summonerId": 1001, "accountId": 2002}, 200, None)
        if "current-summoner" in path
        else (True, {"accountId": 2002, "itemSets": []}, 200, None)
        if method == "GET"
        else (captured.update({"body": body}) or (True, {"ok": True}, 200, None))
    )):
        res = lcu_tools.apply_recommended_item_set(_FakeCore(), 157, None, hero_name="亚索", custom_blocks=blocks)
    assert res["ok"] is True
    assert res["blockCount"] == len(blocks)
    assert captured["body"]["itemSets"][0]["blocks"][0]["type"] == "出门装备"


def test_build_tab_hud_payload_filters_owned_and_renders_rgba(tmp_path):
    live_raw = {
        "activePlayer": {"riotId": "Me#CN1"},
        "allPlayers": [
            {"riotId": "Me#CN1", "team": "ORDER", "level": 9, "isDead": False,
             "scores": {"kills": 2, "deaths": 6, "assists": 4},
             "items": [{"itemID": 3032, "count": 1}]},
            {"riotId": "E0#CN1", "team": "CHAOS", "level": 11, "isDead": False,
             "scores": {"kills": 15, "deaths": 2, "assists": 10},
             "items": [{"itemID": 3032, "count": 1}, {"itemID": 6333, "count": 1}, {"itemID": 3153, "count": 1}]},
        ],
        "gameData": {"gameTime": 500.0, "gameMode": "ARAM"},
        "events": {"Events": [{"EventName": "TurretKilled", "TurretName": "Turret_T100_L1_P1_ID"}]},
    }
    payload = SYNR.build_tab_hud_payload(
        157,
        picked_augments=[3081],
        prior_winrate=0.49,
        live_raw=live_raw,
        item_prices={3032: 3000, 6333: 3200, 3153: 3200},
    )
    assert payload["live"] is not None
    assert payload["live"]["ff8Ready"] is True
    # 3032 已买，应被自动剔除，只留下未买的联动装 3153
    syn_ids = [x["itemId"] for x in payload["synergyItems"]]
    assert 3032 not in syn_ids
    assert 3153 in syn_ids

    # 离线渲染 3 行选卡原生层 & Tab 连携出装条
    badge_img = AOV.render_card_badge_rgba(360, 110, {
        "isBest": True,
        "matched": True,
        "line1": "★ 推荐首选 · 第1名 · 高分",
        "line2": "S+级 · 胜率 62.1% (+3.0%) · 选率 8.2%",
        "line3": "⚡协同:高频触发 · 配装:破败王者之刃(+1.7%)",
    }, scale=2)
    assert badge_img.size == (360, 110)

    hud_img = AOV.render_tab_hud_rgba(720, 114, payload, scale=2)
    assert hud_img.size == (720, 114)


def test_bridge_has_independent_tab_hud_and_synergy_apis():
    pyw_path = os.path.join(os.path.dirname(__file__), "HaidouKit.pyw")
    with open(pyw_path, "r", encoding="utf-8") as f:
        src = f.read()
    assert 'self.cfg.setdefault("tab_hud_enabled", False)' in src
    assert "def set_tab_hud(self, enabled):" in src
    assert "def preview_tab_hud(self, seconds=4.0):" in src
    assert "def get_synergy_summary(self):" in src
    assert "def sync_synergy_data(self):" in src
    assert '"tabHud": bool(self.cfg.get("tab_hud_enabled"))' in src


def test_overlay_rank28_fallback_never_beats_rank10_mayhem():
    results = [
        {"idx": 0, "name": "第28名回退卡", "matched": True},
        {"idx": 1, "name": "第10名实测卡", "matched": True},
        {"idx": 2, "name": "第35名弱卡", "matched": True},
    ]
    info = {
        "第28名回退卡": {"rank": 28, "total": 45, "pickRate": 0.03, "winRate": None, "grade": "C", "source": "tencent"},
        "第10名实测卡": {"rank": 10, "total": 45, "pickRate": 0.08, "winRate": 0.54, "score": 0.025, "grade": "S", "source": "mayhem"},
        "第35名弱卡": {"rank": 35, "total": 45, "pickRate": 0.02, "winRate": 0.46, "score": -0.025, "grade": "D", "source": "mayhem"},
    }
    assert AOV.select_best_card_idx(results, info=info) == 1


def test_owned_item_reverse_synergy_boosts_matching_augment():
    rank_info = {
        "命运之武器": {"augmentId": 3081, "rank": 2, "score": 0.025, "winRate": 0.515, "deltaWinRate": 0.025, "pickRate": 0.09, "grade": "S", "source": "mayhem"},
    }
    enriched = SYNR.enrich_augment_ranks(2, rank_info, owned_items=[2517])
    d = enriched["命运之武器"]
    assert d["matchedOwnedItems"]
    assert d["matchedOwnedItems"][0]["name"] == "无穷饥渴"
    assert d["itemSynergyBoost"] > 0
    assert d["effectiveScore"] > d["score"]

    img = AOV.render_card_badge_rgba(360, 110, {
        "isBest": True,
        "matched": True,
        "line1": "★ 推荐首选 · 第2名",
        "line2": "S级 · 胜率 51.5% (+2.5%) · 选率 9.0%",
        "line3": "◆契合已买:无穷饥渴(+5.8%)",
    }, scale=2)
    assert img.size == (360, 110)


def test_pick_click_capture_uses_hit_state_and_bounds():
    import importlib.util
    import time

    pyw_path = os.path.join(os.path.dirname(__file__), "HaidouKit.pyw")
    with open(pyw_path, "r", encoding="utf-8") as f:
        src = f.read()
    assert 'elif prev_state == "hit" and cur_state in ("scanning", "miss", "idle"):' in src

    # 提取静态方法 _hit_test_card_at 的逻辑通过 compile/exec 或直接导入测试
    spec = importlib.util.spec_from_file_location("haidoukit_mod", pyw_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    cards = [
        {"idx": 0, "name": "命运之武器", "matched": True, "cardBox": (100, 200, 300, 500)},
        {"idx": 1, "name": "科学狂人", "matched": True, "cardBox": (450, 200, 300, 500)},
    ]
    geo = {"origin": (50, 40), "cardBoxes": [(100, 200, 300, 500), (450, 200, 300, 500)]}
    # 命中第二张卡底部“选择”按钮（50+460=510, 40+730=770，在 200 + 500*1.15 = 775 之内）
    assert mod.BridgeAPI._hit_test_card_at(cards, geo, 510, 770) == "科学狂人"
    assert mod.BridgeAPI._hit_test_card_at(cards, geo, 10, 10) is None

    # 模拟点击瞬间 -> 状态从 hit 切到 scanning 时落盘
    dummy = mod.BridgeAPI.__new__(mod.BridgeAPI)
    dummy._offer_active = True
    dummy._last_aug_cards = cards
    dummy._last_aug_geo = geo
    dummy._pending_pick = None
    dummy._picked_augments = []
    dummy._aug_state = {"state": "hit"}
    dummy._aug_bar = None
    assert dummy._capture_pending_pick(px=510, py=770) == "科学狂人"
    dummy._aug_on_state({"state": "scanning"})
    assert dummy._picked_augments == ["科学狂人"]

    # 超过 2.5s 的旧点击（例如曾点过重随按钮）不误记
    dummy._offer_active = True
    dummy._aug_state = {"state": "hit"}
    dummy._pending_pick = {"name": "命运之武器", "ts": time.time() - 5.0}
    dummy._aug_on_state({"state": "scanning"})
    assert dummy._picked_augments == ["科学狂人"]

    # 2999 游戏时间回退判定新局，自动清空上局已选海克斯
    dummy._last_live_game_time = 520.0
    assert dummy._reset_picked_on_new_game({"gameData": {"gameTime": 12.0}}) is True
    assert dummy._picked_augments == []


def test_hidpi_tab_hud_scales_proportionally():
    img = AOV.render_tab_hud_rgba(1075, 170, {
        "pickedAugments": [{"id": "3081", "name": "命运之武器"}],
        "live": {"gameTimeText": "05:39", "winRate": 0.527, "winRatePct": 52.7,
                 "ff8Ready": False, "secondsToFF8": 141, "verdict": "waiting", "verdictLabel": "未满 8 分钟",
                 "effectiveGoldDiff": 0, "levelDiff": 0.0, "turretDiff": 0, "inhibDiff": 0},
        "synergyItems": [], "nextCoreItems": [], "recommendedItems": [],
    }, scale=2)
    assert img.size == (1075, 170)


def test_missing_item_icon_never_blocks_render_thread():
    import time
    import urllib.request

    def _slow_urlopen(*args, **kwargs):
        time.sleep(2.0)
        raise TimeoutError("blocked")

    t0 = time.perf_counter()
    with patch.object(urllib.request, "urlopen", side_effect=_slow_urlopen):
        res = AOV._load_item_icon_rgba(99999991, 36)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert res is None
    assert elapsed_ms < 100.0


def test_load_item_prices_hits_process_cache():
    import live_winrate as lw

    p1 = lw.load_item_prices()
    p2 = lw.load_item_prices()
    assert p1 is p2
    assert p1.get(3032, 0) > 0
