import json
import os
import re
from types import SimpleNamespace

import pytest

import champ_select_overlay as CSO
import matchup
import players
import spell_stats


_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\u2600-\u27BF"
    "]"
)


def _assert_no_emoji(obj):
    if isinstance(obj, str):
        assert not _EMOJI_RE.search(obj), f"Unexpected emoji in {obj!r}"
    elif isinstance(obj, dict):
        for v in obj.values():
            _assert_no_emoji(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _assert_no_emoji(v)


def test_real_hero_spell_stats_loaded_for_ksante():
    wr_aram = spell_stats.hero_win_rate(897, mode="aram")
    wr_top = spell_stats.hero_win_rate(897, mode="sr", position="top")
    assert isinstance(wr_aram, float) and 30.0 <= wr_aram <= 70.0
    assert isinstance(wr_top, float) and 30.0 <= wr_top <= 70.0

    rec_aram = spell_stats.recommend_spells(897, mode="aram", current_spells=[4, 32])
    assert rec_aram["ok"] is True
    assert rec_aram["source"] == "opgg"
    assert rec_aram["status"] == "optimal"
    _assert_no_emoji(rec_aram)

    rec_sr = spell_stats.recommend_spells(897, mode="sr", position="MIDDLE", current_spells=[4, 7])
    assert rec_sr["ok"] is True
    assert rec_sr["lane"] in ("mid", "top")
    _assert_no_emoji(rec_sr)


def test_spell_stats_bayesian_smoothing_ignores_tiny_sample_flukes(tmp_path):
    p = tmp_path / "spell.json"
    p.write_text(json.dumps({
        "version": "16.24",
        "aram": {
            "897": {
                "winRate": 0.48,
                "spells": [
                    {"ids": [1, 3], "win": 2, "play": 2, "winRate": 1.0, "pickRate": 0.005},
                    {"ids": [4, 32], "win": 530, "play": 1000, "winRate": 0.53, "pickRate": 0.85},
                    {"ids": [4, 7], "win": 45, "play": 100, "winRate": 0.45, "pickRate": 0.10},
                ],
            }
        },
        "sr": {},
    }), encoding="utf-8")

    rec = spell_stats.recommend_spells(897, mode="aram", current_spells=[4, 7], stats_path=str(p))
    assert rec["top"]["label"] == "闪现+雪球"
    assert rec["status"] == "upgrade"
    assert "雪球" in rec["line2"]
    _assert_no_emoji(rec)


def test_spell_stats_fallback_chain_without_json(tmp_path):
    missing = str(tmp_path / "missing.json")
    rec = spell_stats.recommend_spells(
        897, mode="aram", current_spells=[4, 32], roles=["tank"], stats_path=missing, history_path=missing
    )
    assert rec["ok"] is True
    assert rec["source"] == "heuristic"
    assert rec["status"] == "optimal"
    _assert_no_emoji(rec)


def _sgp_game(gid, puuid, win, k, d, a, dmg=18000, taken=22000, heal=1500, shield=0, cc=25, dur=1000, cid=897):
    return {
        "gameId": str(gid),
        "queueId": 450,
        "durationSeconds": dur,
        "isRemake": False,
        "gameCreation": 1798000000000 + gid * 1000,
        "participants": [
            {
                "puuid": puuid, "teamId": 100, "championId": cid, "win": win,
                "kills": k, "deaths": d, "assists": a,
                "damage": dmg, "damageTaken": taken, "damageMitigated": 10000,
                "heal": heal, "shieldTeam": shield, "ccTime": cc,
            },
            # 4 teammates so team totals are realistic
            *[{
                "puuid": f"m{i}", "teamId": 100, "championId": 10 + i, "win": win,
                "kills": 6, "deaths": 6, "assists": 12,
                "damage": 18000, "damageTaken": 16000, "damageMitigated": 4000,
                "heal": 1000, "shieldTeam": 0, "ccTime": 15,
            } for i in range(4)],
        ],
    }


def test_evaluate_teammate_risk_all_tiers_and_tank_fairness():
    # 1. Blacklist overrides everything
    r_blk = players.evaluate_teammate_risk("p1", manual_tag="演员", manual_note="挂机送头")
    assert r_blk["tier"] == "blacklist"
    assert r_blk["badge"] == "标记·演员"
    assert r_blk["tone"] == "danger"
    _assert_no_emoji(r_blk)

    # 2. High-death engage tank with strong KP/damageTaken/CC must NOT be marked pitfall
    tank_games = [
        _sgp_game(i, "p2", i % 2 == 0, k=4, d=10, a=24, dmg=19000, taken=38000, heal=3000, cc=48, dur=1100)
        for i in range(6)
    ]
    r_tank = players.evaluate_teammate_risk("p2", cur_player={"championId": 897}, recent_games=tank_games)
    assert r_tank["tier"] in ("steady", "carry")
    assert r_tank["tier"] != "pitfall"
    _assert_no_emoji(r_tank)

    # 3. Low-KP / low-perf feeder -> pitfall
    bad_games = [
        _sgp_game(i, "p3", False, k=1, d=14, a=3, dmg=5000, taken=12000, heal=0, cc=2, dur=800)
        for i in range(6)
    ]
    r_bad = players.evaluate_teammate_risk("p3", recent_games=bad_games)
    assert r_bad["tier"] == "pitfall"
    assert r_bad["badge"] == "坑货预警"
    assert r_bad["tone"] == "danger"
    _assert_no_emoji(r_bad)

    # 4. 4-loss streak tilt (moderate stats, recent slump)
    tilt_games = [
        _sgp_game(10 - i, "p4", i >= 4, k=4 if i < 4 else 9, d=8 if i < 4 else 5, a=8 if i < 4 else 14,
                  dmg=11000 if i < 4 else 22000, taken=14000, cc=10, dur=1000)
        for i in range(8)
    ]
    r_tilt = players.evaluate_teammate_risk("p4", recent_games=tilt_games)
    assert r_tilt["tier"] == "tilt"
    assert "4连败红温" == r_tilt["badge"]
    _assert_no_emoji(r_tilt)

    # 5. Carry
    carry_games = [
        _sgp_game(i, "p5", True, k=14, d=4, a=18, dmg=32000, taken=18000, cc=28, dur=1000)
        for i in range(6)
    ]
    r_carry = players.evaluate_teammate_risk("p5", recent_games=carry_games)
    assert r_carry["tier"] == "carry"
    assert r_carry["badge"] == "大腿"
    _assert_no_emoji(r_carry)

    # 6. Insufficient sample
    r_unk = players.evaluate_teammate_risk("p6", recent_games=carry_games[:2], score=2450)
    assert r_unk["tier"] == "unknown"
    assert "2450" in r_unk["evidence"]
    _assert_no_emoji(r_unk)


def test_champ_select_preserves_raw_bench_order_and_positions():
    session = {
        "localPlayerCellId": 2,
        "benchEnabled": True,
        "benchChampions": [{"championId": 360}, {"championId": 1}, {"championId": 897}],
        "myTeam": [
            {"cellId": 4, "puuid": "p4", "championId": 0, "championPickIntent": 222, "assignedPosition": "bottom"},
            {"cellId": 2, "puuid": "p2", "championId": 897, "spell1Id": 4, "spell2Id": 12, "assignedPosition": "top"},
        ],
    }
    ctx = matchup.champ_select_context(session, me_puuid="p2", queue_id=420)
    assert ctx.bench_enabled is True
    assert ctx.bench_champions == [360, 1, 897]  # strictly unsorted!
    assert [p["puuid"] for p in ctx.my_slots] == ["p2", "p4"]  # sorted by cellId
    assert ctx.my_slots[0]["assignedPosition"] == "top"
    assert ctx.my_slots[1]["pickIntent"] == 222


def test_overlay_renderers_produce_valid_rgba_without_emoji():
    for mode in ("aram", "sr"):
        pl = CSO.sample_payload(mode=mode)
        _assert_no_emoji(pl)
        if mode == "aram":
            b = CSO.render_bench_rgba(928, 92, pl["bench"])
            assert b.size == (928, 92)
            assert b.getextrema()[3][1] > 0
        t = CSO.render_team_rgba(464, 650, pl["team"], mode=mode)
        assert t.size == (464, 650)
        assert t.getextrema()[3][1] > 0
        s = CSO.render_spells_rgba(350, 61, pl["spells"])
        assert s.size == (350, 61)
        assert s.getextrema()[3][1] > 0


def test_overlay_compact_vs_detailed_rows_and_5_row_centers():
    # Verify exact 5-row center math matches both ARAM and SR client geometry
    n = 5
    centers = [CSO.LAYOUT_SR["team_cy"] + (i - (n - 1) / 2.0) * CSO.LAYOUT_SR["team_dy"] for i in range(n)]
    assert round(centers[0], 4) == 0.1883
    assert round(centers[2], 4) == 0.4105
    assert round(centers[4], 4) == 0.6327

    assert CSO._estimate_hero_name_norm_w("岩雀") < CSO._estimate_hero_name_norm_w("魂锁典狱长")

    # 2-pick-1 phase (heroWinRate=None) + real ARAM 5-man heroes
    rows = [
        {"heroName": "破败之王", "heroWinRate": 52.1, "hasDetail": True, "tone": "gold", "badge": "大腿", "evidence": "近10场70% · 评分76"},
        {"heroName": "魂锁典狱长", "heroWinRate": 50.4, "hasDetail": True, "tone": "normal", "badge": "稳健", "extraBadge": "双排", "evidence": "近10场50% · 评分58"},
        {"heroName": "牧魂人", "heroWinRate": 53.8, "hasDetail": True, "tone": "warn", "badge": "3连败红温", "evidence": "近10场30% · 评分44"},
        {"heroName": "迷失之牙", "heroWinRate": 49.2, "hasDetail": True, "tone": "danger", "badge": "坑货预警", "evidence": "近10场20% · 评分36 · 参团41%"},
        {"heroName": "岩雀", "heroWinRate": None, "hasDetail": True, "tone": "normal", "badge": "稳健", "evidence": "近10场60% · 评分61"},
    ]
    img = CSO.render_team_rgba(430, 667, rows, mode="aram")
    assert img.size == (430, 667)
    assert img.getextrema()[3][1] > 0


def test_resolve_insert_after_handles_null_hwnd():
    assert CSO._hwnd_int(None) == 0
    assert CSO._hwnd_int(CSO.HWND_TOP) == 0
    assert CSO._resolve_insert_after(None, ()) == 0
    assert CSO._rect_occluded_by((100, 100, 200, 100), [(0, 0, 110, 200)]) is False
    assert CSO._rect_occluded_by((100, 100, 200, 100), [(100, 100, 300, 200)]) is True


def test_mode_from_queue_handles_custom_aram_and_flags():
    assert spell_stats.mode_from_queue(3270) == "aram"
    assert spell_stats.mode_from_queue(0, bench_enabled=True) == "aram"
    assert spell_stats.mode_from_queue(0, allow_subset_picks=True) == "aram"
    assert spell_stats.mode_from_queue(420) == "sr"


def test_read_from_lcu_reads_subset_cards_and_clears_after_pick():
    responses = {
        "/lol-gameflow/v1/session": {"phase": "ChampSelect", "gameData": {"queue": {"id": 2400}}},
        "/lol-summoner/v1/current-summoner": {"puuid": "me"},
        "/lol-champ-select/v1/session": {
            "localPlayerCellId": 4,
            "allowSubsetChampionPicks": True,
            "benchEnabled": True,
            "myTeam": [
                {"cellId": 4, "puuid": "me", "championId": 0, "summonerName": "我"},
            ],
        },
        "/lol-lobby-team-builder/champ-select/v1/subset-champion-list": [412, 163],
    }
    core = SimpleNamespace(
        find_lcu=lambda: (1234, "test"),
        lcu_get=lambda _p, _t, path, **kw: responses.get(path),
    )
    ctx = matchup.read_from_lcu(core)
    assert ctx.allow_subset_picks is True
    assert ctx.subset_champions == [412, 163]

    # Once picked (championId > 0), subset_champions clears automatically
    responses["/lol-champ-select/v1/session"]["myTeam"][0]["championId"] = 163
    ctx2 = matchup.read_from_lcu(core)
    assert ctx2.subset_champions == []


def test_render_cards_rgba_2_and_3_cards():
    import hexdata

    hx = hexdata.HexData()
    sample_heroes = [
        {"name": f"H{i}", "id": 1000 + i, "win_rate": 0.60 - i * 0.002}
        for i in range(100)
    ]
    hx.hero_list = sample_heroes
    hx.heroes = {h["name"]: h for h in sample_heroes}
    assert hx.hero_tier(1000) == "T0"
    assert hx.hero_tier(1010) == "T1"
    assert hx.hero_tier(1025) == "T2"
    assert hx.hero_tier(1055) == "T3"
    assert hx.hero_tier(1090) == "T4"
    rk0, tot0 = hx.hero_rank(1000)
    assert (rk0, tot0) == (1, 100)
    assert spell_stats.hero_tier(412, mode="aram") in ("", "T0", "T1", "T2", "T3", "T4", "T5")

    rk412, tot412 = 65, 173
    rk163, tot163 = 105, 173
    cards2 = [
        {"championId": 412, "heroName": "魂锁典狱长", "winRate": 51.2, "rank": rk412, "total": tot412, "tier": "T2", "damageType": "魔法", "buffText": "承伤-5%", "inPriority": False},
        {"championId": 163, "heroName": "岩雀", "winRate": 49.6, "rank": rk163, "total": tot163, "tier": "T3", "damageType": "魔法", "buffText": "", "inPriority": True},
    ]
    _assert_no_emoji(cards2)
    img2 = CSO.render_cards_rgba(1200, 152, cards2)
    assert img2.size == (1200, 152)
    assert img2.getextrema()[3][1] > 0

    img2_flat = CSO.render_cards_rgba(1040, 81, cards2)
    assert img2_flat.size == (1040, 81)
    assert img2_flat.getextrema()[3][1] > 0

    cards3 = cards2 + [
        {"championId": 234, "heroName": "破败之王", "winRate": 52.7, "rank": 23, "total": 173, "tier": "T1", "damageType": "物理", "buffText": "输出+5%", "inPriority": False},
    ]
    img3 = CSO.render_cards_rgba(1200, 152, cards3)
    assert img3.size == (1200, 152)
    assert img3.getextrema()[3][1] > 0


def test_verify_card_order_reorders_reversed_candidates(tmp_path):
    from PIL import Image

    # Synthetic 2-card client image: left is bright cyan, right is warm orange
    icon_left = tmp_path / "101.png"
    icon_right = tmp_path / "202.png"
    Image.new("RGB", (64, 64), (20, 210, 220)).save(icon_left)
    Image.new("RGB", (64, 64), (235, 110, 30)).save(icon_right)

    screen = Image.new("RGB", (1000, 560), (10, 15, 22))
    # Left slot center 0.4155 -> x in [353..477], y in [151..288]
    screen.paste(Image.new("RGB", (124, 137), (20, 210, 220)), (353, 151))
    # Right slot center 0.5845 -> x in [522..646], y in [151..288]
    screen.paste(Image.new("RGB", (124, 137), (235, 110, 30)), (522, 151))

    reversed_items = [
        {"championId": 202, "heroName": "RightHero"},
        {"championId": 101, "heroName": "LeftHero"},
    ]
    out = CSO.verify_card_order(
        reversed_items,
        source_image=screen,
        hero_icon_fn=lambda cid: str(tmp_path / f"{cid}.png"),
    )
    assert [c["championId"] for c in out] == [101, 202]


def test_pick_subset_champion_patches_and_completes(monkeypatch):
    import lcu_tools

    calls = []

    def fake_lcu_req(core, path, method="GET", body=None, timeout=4.0):
        calls.append((method, path, body))
        if path == "/lol-champ-select/v1/session":
            return True, {
                "localPlayerCellId": 4,
                "actions": [[
                    {"id": 77, "actorCellId": 4, "type": "pick", "completed": False},
                ]],
            }, 200, None
        return True, {}, 200, None

    monkeypatch.setattr(lcu_tools, "_lcu_req", fake_lcu_req)
    res = lcu_tools.pick_subset_champion(SimpleNamespace(), 163)
    assert res == {"ok": True, "championId": 163, "actionId": 77}
    assert ("PATCH", "/lol-champ-select/v1/session/actions/77", {"championId": 163, "completed": True}) in calls
    assert ("POST", "/lol-champ-select/v1/session/actions/77/complete", None) in calls
