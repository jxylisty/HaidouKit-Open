#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import time
from types import SimpleNamespace

import pytest

import automation
import chroma_store


def _wait_job_done(mgr, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        st = mgr.status()
        if not st["running"]:
            return st
        time.sleep(0.02)
    raise AssertionError("Purchase job did not finish in time")


def test_is_valid_lcu_asset_path():
    assert chroma_store.is_valid_lcu_asset_path("/lol-game-data/assets/ASSETS/Characters/Annie/Chroma.png")
    assert chroma_store.is_valid_lcu_asset_path("/lol-game-data/assets/v1/champion-icons/1.png")
    assert not chroma_store.is_valid_lcu_asset_path("")
    assert not chroma_store.is_valid_lcu_asset_path("/lol-store/v1/catalog")
    assert not chroma_store.is_valid_lcu_asset_path("/lol-game-data/assets/../secret.png")
    assert not chroma_store.is_valid_lcu_asset_path("/lol-game-data/assets/a\\b.png")
    assert not chroma_store.is_valid_lcu_asset_path("/lol-game-data/assets/a.png?x=1")
    assert not chroma_store.is_valid_lcu_asset_path("/lol-game-data/assets/a.png#frag")
    assert not chroma_store.is_valid_lcu_asset_path("/lol-game-data/assets/a\n.png")


def test_classify_chroma_color():
    assert chroma_store.classify_chroma_color(["#141619"]) == "black"
    assert chroma_store.classify_chroma_color(["#F5F7FA"]) == "white"
    assert chroma_store.classify_chroma_color(["#FF66B2"]) == "pink"
    assert chroma_store.classify_chroma_color(["#D32F2F"]) == "red"
    assert chroma_store.classify_chroma_color(["#E8B84B"]) == "gold"
    assert chroma_store.classify_chroma_color(["#2DA130"]) == "green"
    assert chroma_store.classify_chroma_color(["#2756CE"]) == "blue"
    assert chroma_store.classify_chroma_color(["#7E3AF2"]) == "purple"
    # 名称兜底识别粉色系
    assert chroma_store.classify_chroma_color([], "星之守护者 玫瑰粉") == "pink"


def test_scan_chroma_store_mocked(monkeypatch):
    chroma_store.invalidate_scan_cache()
    with chroma_store._SCAN_LOCK:
        chroma_store._STATIC_CACHE["port"] = None
        chroma_store._STATIC_CACHE["ts"] = 0.0

    fake_core = SimpleNamespace(find_lcu=lambda force=False: (55555, "tok"))

    catalog = [
        # 1. 合法 2000 IP 炫彩（已拥有英雄+原皮，未拥有炫彩）
        {
            "itemId": 104037,
            "inventoryType": "CHAMPION_SKIN",
            "subInventoryType": "RECOLOR",
            "active": True,
            "prices": [{"currency": "IP", "cost": 2000}, {"currency": "RP", "cost": 2000}],
            "itemRequirements": [
                {"inventoryType": "CHAMPION", "itemId": 104},
                {"inventoryType": "CHAMPION_SKIN", "itemId": 104035},
            ],
            "localizations": {"zh_CN": {"name": "光明哨兵 格雷福斯 森林抗击者"}},
            "releaseDate": "2022-01-01",
        },
        # 2. 合法 10000 IP 绿炫彩
        {
            "itemId": 104038,
            "inventoryType": "CHAMPION_SKIN",
            "subInventoryType": "RECOLOR",
            "active": True,
            "prices": [{"currency": "IP", "cost": 10000}],
            "itemRequirements": [
                {"inventoryType": "CHAMPION", "itemId": 104},
                {"inventoryType": "CHAMPION_SKIN", "itemId": 104035},
            ],
            "localizations": {"zh_CN": {"name": "光明哨兵 格雷福斯 翡翠"}},
            "releaseDate": "2022-01-01",
        },
        # 3. 已拥有炫彩
        {
            "itemId": 104039,
            "inventoryType": "CHAMPION_SKIN",
            "subInventoryType": "RECOLOR",
            "active": True,
            "prices": [{"currency": "IP", "cost": 2000}],
            "itemRequirements": [
                {"inventoryType": "CHAMPION", "itemId": 104},
                {"inventoryType": "CHAMPION_SKIN", "itemId": 104035},
            ],
            "localizations": {"zh_CN": {"name": "光明哨兵 格雷福斯 黑曜"}},
        },
        # 4. 假 0 精粹占位条目，必须过滤
        {
            "itemId": 104040,
            "inventoryType": "CHAMPION_SKIN",
            "subInventoryType": "RECOLOR",
            "active": True,
            "prices": [{"currency": "IP", "cost": 0}],
            "itemRequirements": [
                {"inventoryType": "CHAMPION", "itemId": 104},
                {"inventoryType": "CHAMPION_SKIN", "itemId": 104035},
            ],
        },
        # 5. 仅有体验卡（rental=True）的原皮，不能算已拥有
        {
            "itemId": 10011,
            "inventoryType": "CHAMPION_SKIN",
            "subInventoryType": "RECOLOR",
            "active": True,
            "prices": [{"currency": "IP", "cost": 2000}],
            "itemRequirements": [
                {"inventoryType": "CHAMPION", "itemId": 10},
                {"inventoryType": "CHAMPION_SKIN", "itemId": 10002},
            ],
            "localizations": {"zh_CN": {"name": "末世天使 凯尔 智慧之翼"}},
        },
        # 6. 未拥有原皮但有战利品碎片的皮肤炫彩
        {
            "itemId": 105028,
            "inventoryType": "CHAMPION_SKIN",
            "subInventoryType": "RECOLOR",
            "active": True,
            "prices": [{"currency": "IP", "cost": 2000}],
            "itemRequirements": [
                {"inventoryType": "CHAMPION", "itemId": 105},
                {"inventoryType": "CHAMPION_SKIN", "itemId": 105026},
            ],
            "localizations": {"zh_CN": {"name": "宇航员 菲兹 重力弹弓"}},
        },
    ]

    skins_json = {
        "104035": {
            "id": 104035,
            "name": "光明哨兵 格雷福斯",
            "tilePath": "/lol-game-data/assets/graves_tile.jpg",
            "splashPath": "/lol-game-data/assets/graves_splash.jpg",
            "rarity": "kEpic",
            "skinLines": [{"id": 142}],
            "chromas": [
                {"id": 104037, "name": "森林抗击者", "colors": ["#2DA130"], "chromaPath": "/lol-game-data/assets/c104037.png"},
                {"id": 104038, "name": "翡翠", "colors": ["#22C55E"], "chromaPath": "/lol-game-data/assets/c104038.png"},
                {"id": 104039, "name": "黑曜", "colors": ["#111111"], "chromaPath": "/lol-game-data/assets/c104039.png"},
                {"id": 104041, "name": "红宝石", "colors": ["#D33528"], "chromaPath": "/lol-game-data/assets/c104041.png", "description": "礼包专属"},
            ],
        },
        "10002": {"id": 10002, "name": "末世天使 凯尔", "chromas": []},
        "105026": {"id": 105026, "name": "宇航员 菲兹", "chromas": []},
    }

    def fake_req(port, token, path, method="GET", body=None, timeout=3.5):
        if path.startswith("/lol-inventory/v1/wallet"):
            return True, {"lol_blue_essence": 25000, "RP": 600, "lol_orange_essence": 1200, "lol_mythic_essence": 10}, 200
        if path == "/lol-store/v1/catalog":
            return True, catalog, 200
        if "CHAMPION_SKIN" in path:
            return True, [
                {"itemId": 104035, "owned": True, "rental": False},
                {"itemId": 104039, "owned": True, "rental": False},
                {"itemId": 10002, "owned": True, "rental": True},  # 体验卡！
            ], 200
        if "CHAMPION" in path:
            return True, [
                {"itemId": 104, "owned": True, "rental": False},
                {"itemId": 10, "owned": True, "rental": False},
                {"itemId": 105, "owned": True, "rental": False},
            ], 200
        if path == "/lol-game-data/assets/v1/skins.json":
            return True, skins_json, 200
        if path == "/lol-game-data/assets/v1/skinlines.json":
            return True, [{"id": 142, "name": "光明哨兵"}], 200
        if path == "/lol-game-data/assets/v1/champion-summary.json":
            return True, [
                {"id": 104, "name": "格雷福斯", "alias": "Graves", "squarePortraitPath": "/lol-game-data/assets/g.png"},
                {"id": 10, "name": "凯尔", "alias": "Kayle", "squarePortraitPath": "/lol-game-data/assets/k.png"},
                {"id": 105, "name": "菲兹", "alias": "Fizz", "squarePortraitPath": "/lol-game-data/assets/f.png"},
            ], 200
        if path == "/lol-champion-mastery/v1/local-player/champion-mastery":
            return True, [{"championId": 104, "championPoints": 88000, "championLevel": 7}], 200
        if path == "/lol-loot/v1/player-loot":
            return True, [{"type": "SKIN_RENTAL", "displayCategories": "SKIN", "storeItemId": 105026, "count": 1, "itemDesc": "宇航员 菲兹", "upgradeEssenceValue": 1050}], 200
        return False, None, 404

    monkeypatch.setattr(automation, "_req", fake_req)
    res = chroma_store.scan_chroma_store(fake_core, force=True)

    assert res["ok"] is True
    assert res["emporiumOpen"] is True
    assert res["wallet"]["blueEssence"] == 25000
    assert res["summary"]["buyable2kCount"] == 1
    assert res["summary"]["buyable10kCount"] == 1
    assert res["summary"]["ownedBaseSkinCount"] == 1
    assert res["summary"]["lootOpportunityCount"] == 1

    graves = next(s for s in res["skins"] if s["baseSkinId"] == 104035)
    assert graves["skinlineNames"] == ["光明哨兵"]
    assert graves["masteryPoints"] == 88000
    c_map = {c["id"]: c for c in graves["chromas"]}
    assert c_map[104037]["buyable"] is True and c_map[104037]["isTenK"] is False
    assert c_map[104038]["buyable"] is True and c_map[104038]["isTenK"] is True
    assert c_map[104039]["owned"] is True and c_map[104039]["buyable"] is False
    assert 104040 not in c_map  # cost==0 已被过滤
    assert c_map[104041]["status"] == "unavailable"

    kayle = next(s for s in res["skins"] if s["baseSkinId"] == 10002)
    assert kayle["ownedBaseSkin"] is False
    assert kayle["chromas"][0]["status"] == "missing_base"


def test_build_strategy_selection():
    groups = [
        {
            "baseSkinId": 1001,
            "championId": 1,
            "masteryPoints": 50000,
            "ownedBaseSkin": True,
            "ownedChampion": True,
            "chromas": [
                {"id": 1002, "buyable": True, "ipPrice": 2000, "colorGroup": "blue"},
                {"id": 1003, "buyable": True, "ipPrice": 2000, "colorGroup": "pink"},
                {"id": 1004, "buyable": True, "ipPrice": 10000, "colorGroup": "green"},
            ],
        },
        {
            "baseSkinId": 2001,
            "championId": 2,
            "masteryPoints": 30000,
            "ownedBaseSkin": True,
            "ownedChampion": True,
            "chromas": [
                {"id": 2002, "buyable": True, "ipPrice": 2000, "colorGroup": "red"},
                {"id": 2003, "buyable": True, "ipPrice": 2000, "colorGroup": "black"},
            ],
        },
    ]

    # 颜色优先(pink) + 每皮肤轮换，默认排除 10k
    r1 = chroma_store.build_strategy_selection(groups, balance=100000, max_price=2000, colors=["pink"], round_robin=True)
    assert r1["selectedIds"] == [1003, 1002, 2002, 2003]
    assert r1["totalCost"] == 8000

    # 预算限制 4000 且不选颜色，轮换先各拿1个
    r2 = chroma_store.build_strategy_selection(groups, balance=100000, max_price=2000, round_robin=True, budget=4000)
    assert r2["selectedIds"] == [1002, 2002]
    assert r2["totalCost"] == 4000

    # limit=1
    r3 = chroma_store.build_strategy_selection(groups, balance=100000, max_price=2000, limit=1)
    assert r3["count"] == 1


def test_purchase_manager_mocked(monkeypatch, tmp_path):
    log_file = tmp_path / "purchases.jsonl"
    mgr = chroma_store.ChromaPurchaseManager(log_path=str(log_file))
    fake_core = SimpleNamespace(find_lcu=lambda force=False: (55555, "tok"))

    # 空清单被拒绝
    assert mgr.start(fake_core, [])["ok"] is False

    catalog = [
        {
            "itemId": 111,
            "inventoryType": "CHAMPION_SKIN",
            "subInventoryType": "RECOLOR",
            "active": True,
            "prices": [{"currency": "IP", "cost": 2000}],
            "itemRequirements": [{"inventoryType": "CHAMPION", "itemId": 1}, {"inventoryType": "CHAMPION_SKIN", "itemId": 100}],
            "localizations": {"zh_CN": {"name": "合法炫彩 A"}},
        },
        {
            "itemId": 222,
            "inventoryType": "CHAMPION_SKIN",
            "subInventoryType": "RECOLOR",
            "active": True,
            "prices": [{"currency": "IP", "cost": 2000}],
            "itemRequirements": [{"inventoryType": "CHAMPION", "itemId": 1}, {"inventoryType": "CHAMPION_SKIN", "itemId": 100}],
            "localizations": {"zh_CN": {"name": "失败炫彩 B"}},
        },
        {
            "itemId": 333,
            "inventoryType": "CHAMPION_SKIN",
            "subInventoryType": "RECOLOR",
            "active": True,
            "prices": [{"currency": "RP", "cost": 2000}],
            "itemRequirements": [{"inventoryType": "CHAMPION", "itemId": 1}, {"inventoryType": "CHAMPION_SKIN", "itemId": 100}],
            "localizations": {"zh_CN": {"name": "纯点券炫彩 C"}},
        },
        {
            "itemId": 444,
            "inventoryType": "CHAMPION_SKIN",
            "subInventoryType": "RECOLOR",
            "active": True,
            "prices": [{"currency": "IP", "cost": 2000}],
            "itemRequirements": [{"inventoryType": "CHAMPION", "itemId": 1}, {"inventoryType": "CHAMPION_SKIN", "itemId": 100}],
            "localizations": {"zh_CN": {"name": "已拥有炫彩 D"}},
        },
    ]

    posted = []

    def fake_req(port, token, path, method="GET", body=None, timeout=3.5):
        if path.startswith("/lol-inventory/v1/wallet"):
            return True, {"lol_blue_essence": 3000}, 200
        if path == "/lol-store/v1/catalog":
            return True, catalog, 200
        if "CHAMPION_SKIN" in path:
            return True, [{"itemId": 100, "owned": True, "rental": False}, {"itemId": 444, "owned": True, "rental": False}], 200
        if "CHAMPION" in path:
            return True, [{"itemId": 1, "owned": True, "rental": False}], 200
        if path == "/lol-purchase-widget/v2/purchaseItems" and method == "POST":
            posted.append(body)
            iid = body["items"][0]["itemKey"]["itemId"]
            if iid == 111:
                return True, {"transactions": [{"transactionId": "tx-1"}]}, 200
            return False, "Store error", 400
        return False, None, 404

    monkeypatch.setattr(automation, "_req", fake_req)

    # 333(纯点券) 和 444(已拥有) 会被前置拦截，111 成功扣 2000 剩 1000，222 余额不足(1000 < 2000)跳过
    res = mgr.start(
        fake_core,
        [
            {"id": 333, "price": 2000, "name": "纯点券炫彩 C"},
            {"id": 444, "price": 2000, "name": "已拥有炫彩 D"},
            {"id": 111, "price": 999, "name": "合法炫彩 A"},  # 故意传错价格，验证后端以实时目录 2000 为准
            {"id": 222, "price": 2000, "name": "失败炫彩 B"},
        ],
        min_interval=0.0,
        max_interval=0.0,
    )
    assert res["ok"] is True
    final_st = _wait_job_done(mgr)
    assert final_st["succeeded"] == 1
    assert final_st["failed"] == 0
    assert final_st["skipped"] == 3
    assert final_st["balance"] == 1000
    assert len(posted) == 1
    assert posted[0]["items"][0]["purchaseCurrencyInfo"]["currencyType"] == "IP"
    assert posted[0]["items"][0]["purchaseCurrencyInfo"]["price"] == 2000

    hist = mgr.history(limit=10)
    assert hist["ok"] is True
    assert len(hist["items"]) == 1
    assert hist["items"][0]["id"] == 111
    assert hist["items"][0]["status"] == "ok"
