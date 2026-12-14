from history_store import HistoryStore


def participant(puuid, team, win=False, **stats):
    return {
        "teamId": team, "puuid": puuid, "name": puuid, "win": win,
        "championId": 1, "kills": 0, "deaths": 0, "assists": 0, **stats,
    }


def game(gid, queue, players):
    return {
        "gameId": str(gid), "gameCreation": gid, "queueId": queue,
        "queueName": "海克斯大乱斗" if queue == 2400 else "其他",
        "durationSeconds": 900, "participants": players,
    }


def test_single_review_preserves_zero_and_uses_complete_team_denominators(tmp_path):
    store = HistoryStore(str(tmp_path / "history.json"))
    me = participant("me", 100, True, kills=1, assists=2, damage=600, trueDamage=0, damageTaken=400)
    ally = participant("ally", 100, True, kills=3, damage=400)
    other = participant("other", 200, damage=2000, trueDamage=200)
    store._upsert_game(game(1, 2400, [me, ally, other]))
    result = store.build_match_review("1")
    row = result["rows"][0]
    assert row["stats"]["trueDamage"] == 0
    assert row["stats"]["physDamage"] is None
    assert row["contribution"]["damage"] == 60.0
    assert row["contribution"]["killParticipation"] == 75.0
    assert row["contribution"]["damageTaken"] is None
    assert result["rows"][2]["contribution"]["killParticipation"] is None


def test_single_review_uses_nullable_lcu_stats_and_keeps_arena_individual(tmp_path):
    store = HistoryStore(str(tmp_path / "history.json"))
    normalized = store._norm_lcu_game({
        "gameId": 2, "queueId": 1750, "gameDuration": 900,
        "participants": [
            {"teamId": 100, "stats": {"win": True, "kills": 1, "totalDamageDealt": 500,
                                      "trueDamageDealtToChampions": 0}},
            {"teamId": 200, "stats": {"win": False, "kills": 2}},
        ],
    })
    store._upsert_game(normalized)
    result = store.build_match_review("2")
    assert result["teams"] == []
    assert result["rows"][0]["stats"]["allDamage"] == 500
    assert result["rows"][0]["stats"]["trueDamage"] == 0
    assert result["rows"][0]["stats"]["physDamage"] is None
    assert result["rows"][0]["contribution"]["killParticipation"] is None


def test_self_review_computes_local_perf_streak_and_augments(tmp_path):
    store = HistoryStore(str(tmp_path / "history.json"))
    others = [f"p{i}" for i in range(1, 10)]

    def roster(won, augments=(), last="p9"):
        return [participant("me", 100, won, augments=augments, damage=22000, kills=8, deaths=3, assists=10)] + [
            participant(puuid, 100 if idx <= 4 else 200, won if idx <= 4 else not won)
            for idx, puuid in enumerate(others[:8] + [last], 1)
        ]

    for match in (
        game(1, 2400, roster(False, [7, 7, 8])),
        game(2, 2400, roster(True, [7])),
        game(3, 450, roster(True, [99])),
        game(4, 2400, roster(True)),
    ):
        store._upsert_game(match)

    result = store.build_self_review("me", window=0)
    assert result["gamesCount"] == 4
    assert result["metrics"]["winRate"] == 75.0
    assert result["metrics"]["currentStreak"] == 3
    assert result["metrics"]["avgPerfScore"] > 0
    assert result["metrics"]["avgPerfDelta"] > 0
    assert result["metrics"]["mvpCount"] == 3
    assert result["metrics"]["svpCount"] == 1
    assert result["hexGamesCount"] == 3
    assert result["augmentRecordedGamesCount"] == 2
    assert [(a["id"], a["games"], a["wins"]) for a in result["topAugments"]] == [(7, 2, 1), (8, 1, 0)]
    assert [p["rollingWinRate"] for p in result["series"]] == [0.0, 50.0, 66.7, 75.0]
    assert store.build_self_review("me", window=2, mode="hex_aram")["metrics"]["winRate"] == 100.0
    assert store.build_self_review("me", window=0, mode="aram")["hexGamesCount"] == 0


def test_single_review_augments_flag_and_rarity_metadata(tmp_path):
    class FakeAssets:
        def hero_name(self, cid): return f"英雄{cid}"
        def hero_icon(self, cid): return f"heroes/{cid}.png"
        def hero_splash(self, cid): return f"heroes/{cid}_splash.jpg"
        def item_icon(self, iid): return f"items/{iid}.png"
        def spell_icon(self, sid): return f"spells/{sid}.png"
        def augment(self, aid):
            return {"id": aid, "name": "珠光护手", "rarity": "棱彩", "desc": "技能可暴击"} if aid == 101 else None
        def augment_icon(self, aid): return f"augments/{aid}.png"

    store = HistoryStore(str(tmp_path / "history.json"))
    store._upsert_game(game(10, 2400, [
        participant("a", 100, True, augments=[101], damage=12000, gold=6000),
        participant("b", 200, False, damage=8000, gold=5000),
    ]))
    store._upsert_game(game(11, 1750, [
        participant("a", 100, True, augments=[101], subteamPlacement=1, damage=15000, gold=7000),
        participant("b", 200, False, subteamPlacement=2, damage=9000, gold=6000),
    ]))
    store._upsert_game(game(12, 450, [
        participant("a", 100, True, damage=10000, gold=5000),
        participant("b", 200, False, damage=9000, gold=5000),
    ]))

    hex_res = store.build_match_review("10", FakeAssets(), lambda p: f"/asset/{p}")
    assert hex_res["match"]["supportsAugments"] is True
    assert hex_res["rows"][0]["augments"][0]["rarity"] == "棱彩"
    assert hex_res["rows"][0]["augments"][0]["rarityColor"] == "#E27CFF"

    arena_res = store.build_match_review("11", FakeAssets(), lambda p: f"/asset/{p}")
    assert arena_res["match"]["supportsAugments"] is True
    assert arena_res["match"]["isArena"] is True
    assert arena_res["teams"] == []
    assert arena_res["rows"][0]["eloTag"] == "第一名"

    aram_res = store.build_match_review("12", FakeAssets(), lambda p: f"/asset/{p}")
    assert aram_res["match"]["supportsAugments"] is False


def test_single_review_elo_awards_and_derived_metrics_preserve_none(tmp_path):
    store = HistoryStore(str(tmp_path / "history.json"))
    players = [
        participant("b1", 100, True, kills=10, deaths=2, assists=8, damage=30000, gold=10000, damageTaken=15000, ccTime=40),
        participant("b2", 100, True, kills=2, deaths=5, assists=10, damage=10000, gold=8000, damageTaken=28000, damageMitigated=12000),
        participant("r1", 200, False, kills=6, deaths=6, assists=4, damage=22000, gold=9000, heal=8000, healTeam=5000, shieldTeam=4000),
        participant("r2", 200, False, kills=1, deaths=6, assists=3, damage=9000, gold=7500),
    ]
    store._upsert_game(game(20, 2400, players))
    store.save_score_entries({
        "b1": {"score": 1600, "tier": "钻石", "tierColor": "#C586FF"},
        "b2": {"score": 1400, "tier": "翡翠", "tierColor": "#2EC4B6"},
        "r1": {"score": 1500, "tier": "钻石", "tierColor": "#C586FF"},
    })

    res = store.build_match_review("20")
    assert res["elo"]["blueAvg"] == 1500
    assert res["elo"]["redAvg"] == 1500
    assert res["elo"]["blueExpectedWin"] == 50.0
    assert res["missingScorePuuids"] == ["r2"]

    b1 = res["rows"][0]
    assert b1["damagePer1kGold"] == 3000
    assert b1["kda"] == 9.0
    assert b1["eloTag"] == "MVP 绝对核心"
    assert b1["perfScore"] > 0

    r2 = res["rows"][3]
    assert r2["stats"]["ccTime"] is None
    assert r2["healShield"] is None

    award_keys = {a["key"]: a["playerIndex"] for a in res["awards"]}
    assert award_keys["damage"] == 0
    assert award_keys["tank"] == 1
    assert award_keys["cc"] == 0
    assert award_keys["support"] == 2
    assert award_keys["efficiency"] == 0


def test_fetch_scores_cached_is_local_only(tmp_path):
    store = HistoryStore(str(tmp_path / "history.json"))
    store.save_score_entries({"a1": {"score": 1500, "status": "ready"}})
    res = store.fetch_scores_cached(None, None, ["a1", "missing_player"])
    assert res["ok"] is True
    assert res["queriedCount"] == 0
    assert res["cachedCount"] == 1
    assert res["scores"]["a1"]["score"] == 1500
    assert "missing_player" not in res["scores"]
