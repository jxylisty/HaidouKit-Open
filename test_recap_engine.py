#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import base64
import io
import os
import tempfile

from PIL import Image

import assets
import history_store as HS
import recap_engine


def test_build_recap_on_real_cache_or_synthetic():
    hs = HS.get()
    a = assets.get()
    res = recap_engine.build_recap(
        hs,
        period="all",
        mode="all",
        assets_mod=a,
        asset_url_fn=lambda p: "/assets/" + os.path.basename(p) if p else "",
        profile_url_fn=lambda i: f"/__profileicon/{i}" if i else "",
    )
    assert res["ok"] is True
    if not res["empty"]:
        assert res["overview"]["games"] > 0
        assert len(res["persona"]["radar"]) == 6
        assert res["persona"]["title"]
        assert len(res["rhythm"]["hours"]) == 24
        assert len(res["rhythm"]["heatmap"]["cells"]) >= 182
        assert len(res["champions"]["top5"]) >= 1
        assert res["champions"]["galaxy"]
        assert res["champions"]["damageKing"]["peakDamage"] > 0
        assert all({"favorite", "peakDamage", "maxWinStreak"} <= row.keys()
                   for row in res["rhythm"]["monthly"])
        assert all({"key", "title", "value", "note", "gameId", "puuid"} <= row.keys()
                   for row in res["awards"]["fun"])
        assert len({row["key"] for row in res["awards"]["fun"]}) == len(res["awards"]["fun"])
        # Verify slot-placeholder augment is excluded
        for aug in res["augments"]["topAugments"]:
            assert aug["rarity"] != "技能"
            assert "栏位" not in aug["name"]


def test_build_recap_empty_mode():
    hs = HS.get()
    res = recap_engine.build_recap(hs, puuid="non-existent-puuid-000", period="all", mode="all")
    assert res["ok"] is True
    assert res["empty"] is True


def test_records_and_champions_keep_their_own_augments():
    from datetime import datetime, timezone
    from threading import RLock
    from types import SimpleNamespace

    player = "sample-player"
    aug_info = {
        1: {"name": "棱彩核心", "rarity": "棱彩"},
        2: {"name": "金色回响", "rarity": "黄金"},
        3: {"name": "技能栏位", "rarity": "技能"},
        4: {"name": "海克斯 未映射", "rarity": "棱彩"},
    }
    champions = {
        8: {"name": "猩红收割者", "alias": "Vladimir"},
        9: {"name": "血港鬼影", "alias": "Pyke"},
    }

    class SampleAssets:
        cached_profile_icons = []

        def augment(self, key):
            return aug_info.get(key)
        def augment_icon(self, key):
            return f"icons/{key}.png" if key in aug_info else ""
        def champion(self, key):
            return champions.get(key, {})
        def hero_icon(self, key):
            return ""
        def hero_splash(self, key):
            return ""
        def profile_icon_bytes(self, icon_id, port=None, token=None):
            self.cached_profile_icons.append((icon_id, port, token))
            return b"local-image", "image/jpeg"

    games = {}
    for index, (champion, damage, augments) in enumerate([
        (8, 1000, [1, 3, 4, 999]),
        (8, 9000, [2, 1, 2]),
        (9, 5000, [2]),
    ]):
        gid = f"sample-{index}"
        me = {
            "puuid": player, "name": "样本玩家", "championId": champion,
            "win": index != 1, "teamId": 100, "kills": 5, "deaths": 2, "assists": 8,
            "damage": damage, "damageTaken": 1000, "augments": augments,
        }
        allies = [{"puuid": "best-mate", "name": "固定队友", "teamId": 100},
                  {"puuid": f"ally-{index}", "teamId": 100}]
        enemies = [{"puuid": f"enemy-{j}-{index}", "teamId": 200} for j in range(2)]
        games[gid] = {
            "gameId": gid, "queueId": 2400,
            "gameCreation": int(datetime(2026, 1, 31, 12, tzinfo=timezone.utc).timestamp())
            if index == 0 else int(datetime(2026, 2, index, 12, tzinfo=timezone.utc).timestamp()),
            "durationSeconds": [1200, 1115, 1500][index],
            "participants": [me, *allies, *enemies],
        }
    hs = SimpleNamespace(
        _lock=RLock(),
        data={"selfPuuid": player, "games": games,
              "summoners": {player: {"profileIconId": 111}, "best-mate": {"profileIconId": 222}},
              "scores": {}, "playerMatches": {}},
        all_scores_map=lambda: {},
        stats=lambda: {"selfPuuid": player},
    )
    class SampleCore:
        def find_lcu(self):
            return 1234, "test-token"

        def lcu_get(self, port, token, path, timeout):
            if path == "/lol-summoner/v1/current-summoner":
                return {"puuid": player, "profileIconId": 745}
            if path == "/lol-summoner/v2/summoners/puuid/best-mate":
                return {"puuid": "best-mate", "profileIconId": 746}
            return None

    sample_assets = SampleAssets()
    result = recap_engine.build_recap(
        hs, period="all", mode="all", assets_mod=sample_assets,
        asset_url_fn=lambda path: "/assets/" + path if path else "",
        profile_url_fn=lambda icon_id: f"/__profileicon/{icon_id}" if icon_id else "",
        core=SampleCore(),
    )

    best = next(row for row in result["records"] if row["key"] == "maxDamage")
    assert best["gameId"] == "sample-1"
    assert best["durationText"] == "18:35"
    assert [aug["name"] for aug in best["augments"]] == ["金色回响", "棱彩核心"]
    assert all(aug["rarity"] != "技能" and "栏位" not in aug["name"] for aug in best["augments"])
    top = {row["id"]: row["topAugment"] for row in result["champions"]["top5"]}
    assert top[8]["name"] == "棱彩核心" and top[8]["games"] == 2
    assert top[9]["name"] == "金色回响" and top[9]["games"] == 1
    daily = result["rhythm"]["daily"]
    assert [row["date"] for row in daily] == ["2026-01-31", "2026-02-01", "2026-02-02"]
    assert [(row["games"], row["wins"]) for row in daily] == [(1, 1), (1, 0), (1, 1)]
    duo = result["social"]["bestDuo"]
    assert duo["name"] == "固定队友"
    assert result["meta"]["profileIconUrl"] == "/__profileicon/745"
    assert duo["profileIconUrl"] == "/__profileicon/746"
    assert sample_assets.cached_profile_icons == [(745, 1234, "test-token"), (746, 1234, "test-token")]
    assert hs.data["summoners"][player]["profileIconId"] == 111

    class OfflineCore:
        def find_lcu(self):
            return None
        def lcu_get(self, *args, **kwargs):
            raise AssertionError("offline fallback must not call LCU")

    offline = recap_engine.build_recap(
        hs, period="all", mode="all", assets_mod=sample_assets,
        profile_url_fn=lambda icon_id: f"/__profileicon/{icon_id}" if icon_id else "",
        core=OfflineCore(),
    )
    assert offline["meta"]["profileIconUrl"] == "/__profileicon/745"
    assert offline["social"]["bestDuo"]["profileIconUrl"] == "/__profileicon/746"
    assert hs.data["summoners"][player]["profileIconId"] == 111
    assert duo["monthly"] == [
        {"month": "2026-01", "games": 1, "wins": 1},
        {"month": "2026-02", "games": 2, "wins": 1},
    ]
    recap = recap_engine.build_recap(hs, assets_mod=sample_assets)
    assert [month["maxWinStreak"] for month in recap["rhythm"]["monthly"]] == [1, 1]

def test_annual_awards_use_filtered_matches_and_exclude_conversions(monkeypatch):
    from threading import RLock
    from types import SimpleNamespace

    monkeypatch.setattr(recap_engine.hexdata, "load", lambda: SimpleNamespace(
        item_price=lambda i: 3000, item_name=lambda i: str(i)))
    games = {}
    for index in range(14):
        win = index < 8
        parts = []
        for pos in range(10):
            parts.append({
                "puuid": str(pos), "name": f"player-{pos}", "championId": pos + 1,
                "teamId": 100 if pos < 5 else 200, "win": win if pos < 5 else not win,
                "kills": 2, "assists": 3, "deaths": 5, "damage": 1000,
                "items": [3031, 3072], "augments": [1004], "heal": 200, "shieldTeam": 100,
            })
        parts[0].update(championId=55 if index < 6 else 66, kills=25, damage=50000, deaths=2)
        if index == 0:
            parts[0]["items"] = [3033, 3033]
            parts[1].update(items=[3089, 3135], kills=0, assists=0, deaths=15, damage=1)
            parts[2]["items"] = [3033, 6695, 3075, 3165, 6609]
            parts[5].update(items=[3003, 3118, 6655, 4645], damage=0, deaths=30)
        if index in (1, 2):
            parts[1].update(items=[3089, 3135, 4645], augments=[1205 if index == 1 else 1206])
        games[str(index)] = {
            "gameId": str(index), "queueId": 2400 if index < 13 else 1700,
            "durationSeconds": 600, "gameCreation": 1780000000 + index * 3600,
            "participants": parts,
        }
    hs = SimpleNamespace(
        _lock=RLock(), data={"selfPuuid": "0", "games": games},
        all_scores_map=lambda: {}, stats=lambda: {"selfPuuid": "0"},
    )
    result = recap_engine.build_recap(hs, mode="hex_aram")
    champs, awards = result["champions"], result["awards"]
    assert champs["top5"][0]["id"] == 66
    assert [(c["id"], c["mvp"]) for c in champs["mvpLeaders"]] == [(55, 6), (66, 2)]
    assert champs["winLeaders"][0]["winRate"] == 100
    assert awards["scoredGames"] == awards["hexGames"] == 13
    svp = next(row for row in awards["fun"] if row["key"] == "svp")
    assert (svp["puuid"], svp["championId"], svp["value"]) == ("0", 66, "5 次 SVP")
    month = result["rhythm"]["monthly"][0]
    assert (month["peakDamage"], month["maxWinStreak"], month["favorite"]["games"]) == (50000, 8, 7)
    assert awards["lowest"]["name"] == awards["unusual"]["name"] == "player-1"
    assert awards["conversions"] == {"toMagic": 1, "toPhysical": 1}
    assert awards["unusual"]["referenceGames"] == 10
    assert [item["id"] for item in awards["unusual"]["rareItems"]] == [3089, 3135]
    bow, fang = awards["utility"]
    assert bow["personal"]["games"] == 1 and bow["withItem"]["games"] == 2
    assert bow["withoutItem"]["games"] == 128 and bow["withItem"]["perMinute"] == 100
    assert fang["personal"]["games"] == 0 and fang["withItem"]["perMinute"] == 50

    # 不同场次的两张卡必须分别取到选中玩家与队友当场的装备和强化。
    games["0"]["participants"][1]["augments"] = [1004, 3071, 1030, 2127]
    games["7"]["participants"][0].update(damage=90000, augments=[1030, 1004])
    games["13"]["participants"][0].update(damage=120000, augments=[1030, 4444])
    art = SimpleNamespace(
        champion=lambda cid: {}, hero_icon=lambda cid: "", hero_splash=lambda cid: "",
        augment=lambda aid: {"name": str(aid), "rarity": "技能" if aid == 4444 else "黄金"},
        augment_icon=lambda aid: "",
    )
    combined = recap_engine.build_recap(hs, assets_mod=art)
    peak, unusual = (combined["awards"][k] for k in ("peak", "unusual"))
    assert combined["champions"]["damageKing"]["peakDamage"] == 120000
    assert {row["id"] for row in combined["champions"]["galaxy"]} == {55, 66}
    assert peak["gameId"] == combined["records"][0]["gameId"] == "13"
    assert peak["damage"] == 120000 and [a["id"] for a in peak["augments"]] == [1030]
    assert unusual["gameId"] == "0" and unusual["puuid"] == "1"
    assert [a["id"] for a in unusual["augments"]] == [1004, 3071, 1030, 2127]
    assert [i["id"] for i in unusual["items"]] == [3089, 3135]
    filtered = recap_engine.build_recap(hs, mode="hex_aram", assets_mod=art)["awards"]
    assert filtered["peak"]["gameId"] == "7"
    assert filtered["peak"]["puuid"] == "0" and filtered["peak"]["damage"] == 90000
    other = recap_engine.build_recap(hs, puuid="2", mode="hex_aram", assets_mod=art)["awards"]
    assert other["peak"]["puuid"] == "2" and other["unusual"]["puuid"] == "1"

    arena = recap_engine.build_recap(hs, mode="arena")
    assert not arena["champions"]["winLeaders"] and not arena["champions"]["mvpLeaders"]
    assert not arena["awards"]["lowest"] and not arena["awards"]["utility"]
    del games["3"]["participants"][1]["augments"]
    games["4"]["participants"][1]["damage"] = None
    sparse = recap_engine.build_recap(hs, mode="hex_aram")["awards"]
    assert sparse["unusual"] is None
    assert sparse["scoredGames"] == 12


def test_fun_awards_include_non_team_matches_and_follow_night_losses(monkeypatch):
    from datetime import datetime
    from types import SimpleNamespace

    monkeypatch.setattr(recap_engine.hexdata, "load", lambda: SimpleNamespace(
        item_name=lambda iid: f"item-{iid}"))
    player = {"puuid":"me", "name":"me", "championId":1, "teamId":100, "win":False,
              "kills":1, "deaths":5, "assists":2, "damage":100, "damageTaken":500,
              "healTeam":100, "shieldTeam":100, "items":[3089], "augments":[1]}
    assets_mod = SimpleNamespace(
        champion=lambda cid: {"name":"hero"}, hero_icon=lambda cid:"",
        hero_splash=lambda cid:"", item_icon=lambda iid:"item.png",
        augment=lambda aid: {"name":"test", "rarity":"黄金"}, augment_icon=lambda aid:"",
    )

    def match(label, when, win, game_id=True, participants=6):
        me = {**player, "win":win}
        others = [{"puuid":f"p{i}", "teamId":200, "win":not win, "kills":1,
                   "deaths":1, "assists":1, "damage":100} for i in range(participants-1)]
        return {"gameId":label if game_id else "", "queueId":450,
                "gameCreation":int(when.timestamp()), "durationSeconds":1200,
                "participants":[me,*others]}, me

    pairs = [
        match("loss-1", datetime(2026, 12, 19, 23, 48), False),
        match("loss-2", datetime(2026, 12, 20, 0, 12), False),
        match("continue", datetime(2026, 12, 20, 0, 27), True),
        match("non-team", datetime(2026, 12, 20, 1, 0), False, participants=6),
        match("missing-id", datetime(2026, 12, 20, 1, 30), False, game_id=False),
    ]
    _, _, awards = recap_engine._match_awards(pairs, assets_mod, lambda path:path, None)
    prizes = {row["key"]:row for row in awards["fun"]}
    assert prizes["night"]["gameId"] == "continue" and prizes["night"]["win"] is True
    assert prizes["deaths"]["gameId"] == "loss-1"
    assert prizes["tank"]["gameId"] == "loss-1"
    assert prizes["support"]["gameId"] == "loss-1"
    assert all("_rank" not in row for row in awards["fun"])
    assert prizes["deaths"]["mode"] and prizes["deaths"]["items"][0]["name"]
    only_losses = recap_engine._match_awards(pairs[:2], assets_mod, lambda path:path, None)[2]
    assert "night" not in {row["key"] for row in only_losses["fun"]}
    later = [match(str(i), datetime(2026, 12, 21, 22, i * 15), i == 3) for i in range(4)]
    extended = recap_engine._match_awards(pairs + later, assets_mod, lambda path:path, None)[2]
    night = next(row for row in extended["fun"] if row["key"] == "night")
    assert (night["gameId"], night["value"]) == ("3", "3 连败后再开")
    # Arena-like mode also receives item detail, even if the history has no ARAM game.
    assert prizes["deaths"]["items"][0]["id"] == 3089


def test_save_recap_png_roundtrip():
    img = Image.new("RGB", (32, 32), (11, 198, 227))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    with tempfile.TemporaryDirectory() as td:
        out = recap_engine.save_recap_png(data_url, filename="test:card?.png", target_dir=td)
        assert out["ok"] is True
        assert os.path.isfile(out["path"])
        assert out["bytes"] == len(buf.getvalue())
        assert ":" not in os.path.basename(out["path"])
        assert "?" not in os.path.basename(out["path"])
