import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import achievements as ach


def _fake_assets():
    return SimpleNamespace(champion_list=[
        {"id": 103, "name": "九尾妖狐", "title": "阿狸", "alias": "Ahri", "roles": ["mage", "assassin"]},
        {"id": 25, "name": "堕落天使", "title": "莫甘娜", "alias": "Morgana", "roles": ["mage", "support"]},
        {"id": 202, "name": "戏命师", "title": "烬", "alias": "Jhin", "roles": ["marksman", "mage"]},
    ])


def _fake_hs(puuid="p-me"):
    return SimpleNamespace(data={
        "selfPuuid": puuid,
        "games": {
            "g1": {
                "queueId": 2400, "gameMode": "KIWI", "isRemake": False,
                "participants": [
                    {"puuid": puuid, "championId": 103, "teamId": 100, "win": True, "kills": 10, "deaths": 2, "assists": 12},
                    {"puuid": "e1", "championId": 202, "teamId": 200, "win": False},
                ],
            },
            "g2": {
                "queueId": 2400, "gameMode": "KIWI", "isRemake": False,
                "participants": [
                    {"puuid": puuid, "championId": 25, "teamId": 100, "win": False, "kills": 3, "deaths": 7, "assists": 10},
                    {"puuid": "e2", "championId": 202, "teamId": 200, "win": True},
                ],
            },
            "g3": {
                "queueId": 2400, "gameMode": "KIWI", "isRemake": False,
                "participants": [
                    {"puuid": puuid, "championId": 103, "teamId": 100, "win": True, "kills": 8, "deaths": 1, "assists": 9},
                    {"puuid": "e3", "championId": 202, "teamId": 200, "win": False},
                ],
            },
            "g_remake": {
                "queueId": 2400, "gameMode": "KIWI", "isRemake": True,
                "participants": [
                    {"puuid": puuid, "championId": 202, "teamId": 100, "win": False, "kills": 0, "deaths": 5, "assists": 0},
                ],
            },
        },
    })


class AchievementsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cache_file = os.path.join(tmp.name, "achievements_cache.json")
        p1 = patch.object(ach, "CACHE_PATH", cache_file)
        p2 = patch.object(ach, "_MEM_CACHE", None)
        p1.start()
        p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)

    def _seed_cache(self, puuid="p-me"):
        fake_core = SimpleNamespace(
            find_lcu=lambda: (12345, "tok"),
            lcu_get=lambda p, t, path: (
                {"puuid": puuid} if "current-summoner" in path else {
                    "602002": {"name": "万变不离其宗", "currentLevel": "MASTER", "currentValue": 1, "completedIds": [103]},
                    "602001": {"name": "竞技场英雄海", "currentLevel": "GOLD", "currentValue": 2, "completedIds": [103, 25]},
                    "101301": {"name": "全随机全英雄", "currentLevel": "GOLD", "currentValue": 1, "completedIds": [25]},
                    "101106": {"name": "极地五杀", "currentLevel": "SILVER", "currentValue": 4, "completedIds": []},
                }
            ),
        )
        res = ach.sync_from_lcu(fake_core)
        self.assertIsNotNone(res)

    def test_arena_aram_and_hex_statuses(self):
        self._seed_cache()
        assets = _fake_assets()
        hs = _fake_hs()

        arena = ach.build_wall(assets, hs, puuid="p-me", mode="arena")
        st_arena = {c["id"]: c["status"] for c in arena["champions"]}
        self.assertEqual(st_arena, {103: "gold", 25: "silver", 202: "none"})
        self.assertEqual(arena["summary"]["goldCount"], 1)

        aram = ach.build_wall(assets, hs, puuid="p-me", mode="aram")
        st_aram = {c["id"]: c["status"] for c in aram["champions"]}
        # Pure ARAM (450) strictly excludes KIWI (2400) games
        self.assertEqual(st_aram, {103: "none", 25: "none", 202: "none"})

        hex_w = ach.build_wall(assets, hs, puuid="p-me", mode="hex_aram")
        st_hex = {c["id"]: c["status"] for c in hex_w["champions"]}
        self.assertEqual(st_hex, {103: "gold", 25: "silver", 202: "none"})

    def test_history_aggregation_excludes_remakes_and_finds_best_nemesis(self):
        self._seed_cache()
        hex_w = ach.build_wall(_fake_assets(), _fake_hs(), puuid="p-me", mode="hex_aram")
        best = hex_w["bestChampions"]
        self.assertEqual(best[0]["id"], 103)
        self.assertEqual((best[0]["wins"], best[0]["games"]), (2, 2))
        nemesis = hex_w["nemesisChampions"]
        self.assertEqual(nemesis[0]["id"], 202)
        self.assertEqual(nemesis[0]["games"], 3)

    def test_offline_cache_persistence_and_badge_helper(self):
        self._seed_cache()
        with patch.object(ach, "_MEM_CACHE", None):
            self.assertIsNone(ach.badge_for(103, "ar", "p-me"))
            self.assertEqual(ach.badge_for(25, "ar", "p-me")["text"], "☆未吃鸡")
            self.assertIsNone(ach.badge_for(25, "aram", "p-me"))
            self.assertEqual(ach.badge_for(103, "aram", "p-me")["text"], "☆待S-")

    def test_get_hero_matches_self_and_enemy(self):
        assets = _fake_assets()
        hs = _fake_hs()

        mine = ach.get_hero_matches(assets, hs, 103, puuid="p-me", mode="hex_aram", as_enemy=False)
        self.assertTrue(mine["ok"])
        self.assertEqual(mine["summary"]["games"], 2)
        self.assertEqual(mine["summary"]["wins"], 2)

        vs_jhin = ach.get_hero_matches(assets, hs, 202, puuid="p-me", mode="hex_aram", as_enemy=True)
        self.assertTrue(vs_jhin["ok"])
        self.assertEqual(vs_jhin["summary"]["games"], 3)
        self.assertEqual(vs_jhin["summary"]["wins"], 2)


if __name__ == "__main__":
    unittest.main()
