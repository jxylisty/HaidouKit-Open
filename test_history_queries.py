import ast
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import history_store as hs
from test_sgp_history import _sample_sgp_entry


class HistoryQueries(unittest.TestCase):
    def test_5v5_queue_labels_from_summary(self):
        store = object.__new__(hs.HistoryStore)
        for queue, expected in {400: "征召匹配", 430: "匹配模式", 480: "迅捷模式", 490: "快速匹配", 420: "单双排位", 440: "灵活组排"}.items():
            with self.subTest(queue=queue):
                game = store._norm_sgp_game(_sample_sgp_entry(queue_id=queue))
                self.assertEqual(game["queueName"], expected)

    def test_cached_profile_never_touches_client(self):
        source = Path(__file__).with_name("HaidouKit.pyw")
        tree = ast.parse(source.read_text(encoding="utf-8-sig"))
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "history_get_profile")
        store = Mock()
        store.build_profile.return_value = {"matches": [], "summoner": {}}
        store.stats.return_value = {}
        client = Mock()
        client.find_lcu.return_value = (100, "synthetic")
        def slow_rank(*args, **kwargs):
            time.sleep(0.20)
        store.fetch_ranked_stats.side_effect = slow_rank
        scope = {"core": client, "HS": SimpleNamespace(get=lambda: store), "AS": SimpleNamespace(get=lambda: None), "asset_url": None, "time": time}
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(source), "exec"), scope)
        start = time.perf_counter()
        result = scope["history_get_profile"](SimpleNamespace(), "example", False)
        elapsed = time.perf_counter() - start
        print(f"cached profile in isolated 200ms-rank fixture: {elapsed*1000:.1f} ms")
        self.assertTrue(result["ok"])
        client.find_lcu.assert_not_called()
        store.fetch_ranked_stats.assert_not_called()
        self.assertEqual(store.build_profile.call_count, 1)

    def test_exact_cached_riot_id_does_not_wait_for_client(self):
        from threading import RLock
        store = object.__new__(hs.HistoryStore)
        store._lock = RLock()
        store.data = {"summoners": {"other": {"puuid": "other", "name": "ExampleNamePlus", "tagLine": "100"}, "example": {"puuid": "example", "name": "ExampleName", "tagLine": "100"}}}
        client = Mock()
        client.find_lcu.return_value = (100, "synthetic")
        def slow_lookup(*args, **kwargs):
            time.sleep(0.20)
        client.lcu_get.side_effect = slow_lookup
        start = time.perf_counter()
        result = store.lookup_summoner(client, "examplename#100")
        print(f"exact lookup in isolated 200ms-lookup fixture: {(time.perf_counter()-start)*1000:.1f} ms")
        self.assertEqual(result["matches"][0]["puuid"], "example")
        client.find_lcu.assert_not_called()


    def test_compact_history_keeps_filters_and_loads_one_full_roster(self):
        import json
        from threading import RLock

        store = object.__new__(hs.HistoryStore)
        store._lock = RLock()
        store._ephemeral_summoners = {}
        store._ephemeral_pm = {}
        store._ephemeral_games = {}
        games = {}
        for i in range(30):
            game = store._norm_sgp_game(_sample_sgp_entry(9100 + i, 430 if i % 3 == 0 else 2400))
            game["gameCreation"] += i * 600000
            games[game["gameId"]] = game
        ids = list(games)
        store.data = {"games": games, "playerMatches": {"me-puuid": ids},
                      "scores": {"en-puuid": {"score": 1234}}}
        assets = Mock()
        assets.hero_icon.side_effect = lambda cid: f"heroes/{cid}.png"
        assets.item_icon.side_effect = lambda iid: f"items/{iid}.png"
        assets.spell_icon.side_effect = lambda sid: f"spells/{sid}.png"
        assets.augment.return_value = {}
        assets.augment_icon.return_value = ""
        url = lambda p: "/" + p

        original = store.build_profile("me-puuid", assets, url)
        original_items = assets.item_icon.call_count
        assets.reset_mock()
        with patch.object(store, "_build_match_detail", wraps=store._build_match_detail) as detail:
            compact = store.build_profile("me-puuid", assets, url, compact=True)
            detail.assert_not_called()
            self.assertLess(assets.item_icon.call_count, original_items)
            self.assertEqual(compact["summary"], original["summary"])
            self.assertEqual(compact["eloSummary"], original["eloSummary"])
            self.assertEqual(compact["coPlayers"], original["coPlayers"])
            self.assertEqual(len(compact["matches"]), 30)
            for old, new in zip(original["matches"], compact["matches"]):
                self.assertEqual({k: v for k, v in old.items() if k not in {"roster", "maxDamage", "maxTaken", "maxHeal", "maxCc"}},
                                 {k: v for k, v in new.items() if k != "roster"})
                self.assertEqual(new["roster"], [{k: p[k] for k in ("puuid", "teamId", "name", "iconUrl")} for p in old["roster"]])
            latest = original["matches"][0]
            full = store.build_match_detail(latest["gameId"], assets, url)
            detail.assert_called_once()
            self.assertEqual(full, {k: latest[k] for k in ("roster", "maxDamage", "maxTaken", "maxHeal", "maxCc")})
            self.assertIsNone(store.build_match_detail("missing", assets, url))
        old_size = len(json.dumps(original, ensure_ascii=False).encode("utf-8"))
        new_size = len(json.dumps(compact, ensure_ascii=False).encode("utf-8"))
        self.assertLess(new_size, old_size * .55)
        print(f"30 synthetic matches: {old_size:,} -> {new_size:,} bytes; single-match roster loaded separately")


if __name__ == "__main__":
    unittest.main()

