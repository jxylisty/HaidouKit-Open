import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import history_store as hs


def _sample_sgp_entry(game_id=9001, queue_id=2400, placement=None):
    return {
        "metadata": {"matchId": f"HN1_{game_id}"},
        "json": {
            "gameId": game_id,
            "platformId": "HN1",
            "gameCreation": 1796900000000,
            "gameDuration": 1100,
            "queueId": queue_id,
            "gameMode": "CHERRY" if queue_id == 1700 else "KIWI",
            "gameType": "MATCHED_GAME",
            "gameVersion": "16.24",
            "participants": [
                {
                    "participantId": 1,
                    "teamId": 100,
                    "win": True,
                    "puuid": "me-puuid",
                    "riotIdGameName": "测试玩家",
                    "riotIdTagline": "1234",
                    "championId": 103,
                    "championName": "Ahri",
                    "profileIcon": 500,
                    "summoner1Id": 4,
                    "summoner2Id": 32,
                    "kills": 12,
                    "deaths": 3,
                    "assists": 15,
                    "totalDamageDealtToChampions": 32000,
                    "physicalDamageDealtToChampions": 2000,
                    "magicDamageDealtToChampions": 28000,
                    "trueDamageDealtToChampions": 2000,
                    "totalDamageDealt": 85000,
                    "totalDamageTaken": 18000,
                    "damageSelfMitigated": 9000,
                    "totalHeal": 4000,
                    "totalHealsOnTeammates": 0,
                    "totalDamageShieldedOnTeammates": 0,
                    "timeCCingOthers": 24,
                    "totalTimeCCDealt": 90,
                    "goldEarned": 15000,
                    "totalMinionsKilled": 40,
                    "neutralMinionsKilled": 0,
                    "item0": 3089,
                    "item1": 4645,
                    "item2": 0,
                    "item3": 0,
                    "item4": 0,
                    "item5": 0,
                    "playerAugment1": 1373,
                    "playerAugment2": 1195,
                    "playerAugment3": 0,
                    "playerAugment4": 0,
                    "playerAugment5": 0,
                    "playerAugment6": 0,
                    "subteamPlacement": placement,
                    "gameEndedInEarlySurrender": False,
                },
                {
                    "participantId": 2,
                    "teamId": 200,
                    "win": False,
                    "puuid": "en-puuid",
                    "riotIdGameName": "对手",
                    "riotIdTagline": "9999",
                    "championId": 202,
                    "championName": "Jhin",
                    "profileIcon": 10,
                    "summoner1Id": 4,
                    "summoner2Id": 7,
                    "kills": 4,
                    "deaths": 8,
                    "assists": 5,
                    "totalDamageDealtToChampions": 16000,
                    "totalDamageDealt": 40000,
                    "totalDamageTaken": 22000,
                    "gameEndedInEarlySurrender": False,
                },
                {
                    "participantId": 3, "teamId": 100, "win": True, "puuid": "p3",
                    "riotIdGameName": "队友3", "championId": 25, "kills": 2, "deaths": 4, "assists": 10,
                },
                {
                    "participantId": 4, "teamId": 200, "win": False, "puuid": "p4",
                    "riotIdGameName": "对手4", "championId": 81, "kills": 3, "deaths": 6, "assists": 4,
                },
            ],
        },
    }


class SgpHistoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = hs.HistoryStore(cache_path=os.path.join(tmp.name, "cache.json"))

    def test_norm_sgp_game_and_build_profile_augments(self):
        fake_assets = SimpleNamespace(
            hero_name=lambda cid: "九尾妖狐" if cid == 103 else "戏命师",
            hero_icon=lambda cid: f"heroes/{cid}.png",
            spell_icon=lambda sid: f"spells/{sid}.png",
            item_icon=lambda iid: f"items/{iid}.png",
            augment=lambda aid: {"name": f"符文{aid}", "rarity": "棱彩"},
            augment_icon=lambda aid: f"augs/{aid}.png",
        )
        g_hex = self.store._norm_sgp_game(_sample_sgp_entry(9001, 2400, None), assets_mod=fake_assets)
        g_arena = self.store._norm_sgp_game(_sample_sgp_entry(9002, 1700, 1), assets_mod=fake_assets)
        self.assertEqual(g_hex["source"], "sgp")
        self.assertEqual(g_hex["participants"][0]["augments"], [1373, 1195])
        self.assertEqual(g_arena["participants"][0]["subteamPlacement"], 1)

        self.store._upsert_game(g_hex, persist=True)
        self.store._upsert_game(g_arena, persist=True)
        prof = self.store.build_profile("me-puuid", assets_mod=fake_assets, asset_url_fn=lambda p: f"/assets/{p}", limit=200)
        self.assertEqual(len(prof["matches"]), 2)
        m_arena = next(m for m in prof["matches"] if m["queueId"] == 1700)
        self.assertEqual(m_arena["subteamPlacement"], 1)
        self.assertEqual([a["id"] for a in m_arena["augments"]], [1373, 1195])

    def test_sync_prefers_sgp_and_falls_back_to_lcu(self):
        fake_core = SimpleNamespace(
            find_lcu=lambda: (12345, "tok"),
            lcu_get=lambda p, t, path, timeout=6: (
                {"puuid": "me-puuid", "gameName": "测试玩家", "tagLine": "1234", "summonerLevel": 100, "profileIconId": 1}
                if "current-summoner" in path else None
            ),
        )
        with patch.object(hs, "detect_lcu_platform", return_value="HN1"), \
             patch.object(self.store, "_fetch_sgp_games", return_value=[_sample_sgp_entry(9003, 2400)]):
            res = self.store.sync_summoner_history(fake_core, puuid=None, count=40, region="HN1")
        self.assertTrue(res["ok"])
        self.assertEqual(res["source"], "sgp")
        self.assertEqual(res["added"], 1)

        with patch.object(hs, "detect_lcu_platform", return_value="HN1"), \
             patch.object(self.store, "_fetch_sgp_games", return_value=None):
            res2 = self.store.sync_summoner_history(fake_core, puuid=None, count=20, region="HN1")
        self.assertTrue(res2["ok"])
        self.assertEqual(res2["source"], "lcu")

    def test_retired_augment_fallback_and_arena_1750(self):
        fake_assets = SimpleNamespace(
            hero_name=lambda cid: "九尾妖狐",
            hero_icon=lambda cid: f"heroes/{cid}.png",
            spell_icon=lambda sid: f"spells/{sid}.png",
            item_icon=lambda iid: f"items/{iid}.png",
            augment=lambda aid: {"name": "尖端发明家", "rarity": "黄金", "iconUrl": "https://cdn/2.png"} if aid == 2 else None,
            augment_icon=lambda aid: "",
        )
        entry = _sample_sgp_entry(9010, 1750, 2)
        entry["json"]["participants"][0]["playerAugment1"] = 2
        entry["json"]["participants"][0]["playerAugment2"] = 378
        g = self.store._norm_sgp_game(entry, assets_mod=fake_assets)
        self.store._upsert_game(g, persist=True)
        prof = self.store.build_profile("me-puuid", assets_mod=fake_assets, asset_url_fn=lambda p: f"/assets/{p}", limit=500)
        m = prof["matches"][0]
        self.assertEqual(m["queueId"], 1750)
        self.assertEqual(m["subteamPlacement"], 2)
        self.assertEqual(m["augments"][0]["name"], "尖端发明家")
        self.assertEqual(m["augments"][0]["iconUrl"], "https://cdn/2.png")
        self.assertEqual(m["augments"][1]["name"], "旧版符文 #378")

    def test_sync_tag_arena_and_empty_tag_no_lcu_fallback(self):
        fake_core = SimpleNamespace(
            find_lcu=lambda: (12345, "tok"),
            lcu_get=lambda p, t, path, timeout=6: (
                {"puuid": "me-puuid", "gameName": "测试玩家", "tagLine": "1234", "summonerLevel": 100, "profileIconId": 1}
                if "current-summoner" in path else None
            ),
        )
        calls = []
        def fake_fetch(core, port, token, puuid, count, region, tag=None):
            calls.append(tag)
            if tag == "q_1750":
                return [_sample_sgp_entry(9020, 1750, 1)]
            if tag == "q_1700":
                return [_sample_sgp_entry(9021, 1700, 2)]
            if tag == "q_450":
                return []
            return None

        with patch.object(hs, "detect_lcu_platform", return_value="HN1"), \
             patch.object(self.store, "_fetch_sgp_games", side_effect=fake_fetch):
            res_ar = self.store.sync_summoner_history(fake_core, puuid=None, count=40, region="HN1", tag="arena")
            res_450 = self.store.sync_summoner_history(fake_core, puuid=None, count=40, region="HN1", tag="q_450")

        self.assertEqual(calls, ["q_1750", "q_1700", "q_450"])
        self.assertEqual((res_ar["source"], res_ar["added"]), ("sgp", 2))
        self.assertEqual((res_450["source"], res_450["added"]), ("sgp", 0))


if __name__ == "__main__":
    unittest.main()
