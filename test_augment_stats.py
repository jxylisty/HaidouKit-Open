import hashlib
import json
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import augment_stats as stats


def hero(source, rows, game_patch="16.23"):
    return {
        "championId": 25,
        "patch": game_patch,
        "snapshotAt": "2026-12-01",
        "source": source,
        "totalAugments": len(rows),
        "byTierFull": {"黄金": [
            {"augmentId": aid, "tier": "黄金", "winRate": wr, "games": games,
             "baselineWinRate": 0.54, "pickRate": 0.1, "withheld": games < 3000}
            for aid, wr, games in rows
        ]},
    }


class WinRateSourcesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        cache = patch.object(stats, "WINRATE_DIR", temp.name, create=True)
        cache.start()
        self.addCleanup(cache.stop)
        aug_meta = {
            "2103": {"name": "狙神飞星", "rarity": "黄金", "slug": "2103"},
            "1133": {"name": "魔法飞弹", "rarity": "黄金", "slug": "1133"},
            "1084": {"name": "穿针引线", "rarity": "黄金", "slug": "1084"},
            "3071": {"name": "黄铜爆音", "rarity": "黄金", "slug": "3071"},
            "1113": {"name": "老练狙神", "rarity": "黄金", "slug": "1113"},
        }
        fake_assets = SimpleNamespace(
            augments=aug_meta,
            champion=lambda cid: {"id": 25, "name": "堕落天使", "alias": "Morgana"} if int(cid) == 25 else None,
            augment=lambda key: (
                dict(aug_meta[str(key)], id=str(key))
                if str(key) in aug_meta
                else next((dict(v, id=k) for k, v in aug_meta.items() if v["name"] == key), None)
            ),
            augment_icon=lambda key: "",
        )
        p_assets = patch("assets.get", return_value=fake_assets)
        p_assets.start()
        self.addCleanup(p_assets.stop)
        p_n2i = patch.dict(stats._n2i_cache, {"data": {v["name"]: int(k) for k, v in aug_meta.items()}})
        p_n2i.start()
        self.addCleanup(p_n2i.stop)
        p_slug = patch.dict(stats._slug_cache, {"data": {25: "morgana"}})
        p_slug.start()
        self.addCleanup(p_slug.stop)
        self.aram = hero("aramhex", [(2103, 0.5434, 264522), (1133, 0.5281, 393081),
                                   (1084, 0.5072, 69843), (3071, 0.5056, 88550)])
        self.hex = hero("hexmayhem", [(1084, 0.4948, 41243), (3071, 0.4958, 56910),
                                      (1113, 0.52, 10000)])

    def test_rank_uses_aramhex_and_fills_missing_from_matching_patch(self):
        with patch.object(stats, "_cached_aramhex", return_value={"heroes": {"25": self.aram}}, create=True), \
             patch.object(stats, "_cached_hexmayhem", return_value=self.hex, create=True):
            names = ["穿针引线", "狙神飞星", "魔法飞弹", "黄铜爆音", "老练狙神"]
            ranked = stats.rank_of(25, names, cache_only=True)
            gold = stats.recommend_grouped(25, per_tier=5, cache_only=True)["黄金"]

        self.assertEqual([r["name"] for r in gold], ["狙神飞星", "魔法飞弹", "老练狙神", "穿针引线", "黄铜爆音"])
        self.assertEqual(ranked["穿针引线"]["games"], 69843)
        self.assertEqual(ranked["穿针引线"]["total"], 5)
        self.assertEqual(ranked["穿针引线"]["source"], "mayhem")
        self.assertEqual(ranked["穿针引线"]["dataSource"], "aramhex")
        self.assertEqual(ranked["穿针引线"]["comparison"]["games"], 41243)
        self.assertEqual(ranked["老练狙神"]["dataSource"], "hexmayhem")
        self.assertGreater(ranked["魔法飞弹"]["score"], ranked["穿针引线"]["score"])

    def test_newer_patch_wins_and_old_patch_is_not_mixed(self):
        self.hex["patch"] = "17.1"
        with patch.object(stats, "_cached_aramhex", return_value={"heroes": {"25": self.aram}}, create=True), \
             patch.object(stats, "_cached_hexmayhem", return_value=self.hex, create=True):
            ranked = stats.rank_of(25, ["穿针引线", "狙神飞星"], cache_only=True)
        self.assertEqual(set(ranked), {"穿针引线"})
        self.assertEqual(ranked["穿针引线"]["patch"], "17.1")
        self.assertEqual(ranked["穿针引线"]["dataSource"], "hexmayhem")

    def test_resync_keeps_last_good_snapshot_and_checks_sequence(self):
        snapshot = {"seq": 20, "patch": "16.23", "heroes": {"25": self.aram}}
        with patch.object(stats, "_fetch_aramhex", side_effect=[snapshot, None, TimeoutError("offline")], create=True) as fetch:
            self.assertEqual(stats.fetch_all_mayhem(force=True)["ok"], 1)
            self.assertEqual(stats.fetch_all_mayhem(force=True)["skipped"], 1)
            result = stats.fetch_all_mayhem(force=True)
        self.assertEqual([c.args for c in fetch.call_args_list], [(None,), (20,), (20,)])
        self.assertEqual(result["ok"], 1)
        self.assertIn("offline", result["refreshError"])
        kept = stats.fetch_mayhem_hero(25, cache_only=True)
        self.assertEqual(kept["totalAugments"], self.aram["totalAugments"])
        self.assertEqual(kept["byTierFull"]["黄金"][0]["winRate"], 0.5434)

    def test_secondary_refresh_reuses_cache_and_keeps_newer_data(self):
        older = {**self.hex, "snapshotAt": "2026-11-28"}
        with patch.object(stats, "_submit_hex_refresh", side_effect=lambda update: update()), \
             patch.dict("sys.modules", {"augment_sources": SimpleNamespace(fetch_hexmayhem=None)}), \
             patch("augment_sources.fetch_hexmayhem", side_effect=[self.hex, older]) as fetch:
            stats._queue_hexmayhem_refresh(25)
            stats._queue_hexmayhem_refresh(25)
            fetch.assert_called_once_with(25, "morgana")
            stats._queue_hexmayhem_refresh(25, force=True)
        self.assertEqual(stats._cached_hexmayhem(25)["snapshotAt"], "2026-12-01")

    def test_missing_winrates_do_not_fall_back_to_popularity(self):
        with patch.object(stats, "fetch_hero") as tencent_hero, \
             patch.object(stats, "fetch_global") as tencent_global:
            self.assertEqual(stats.rank_of(25, ["穿针引线"], cache_only=True), {})
            self.assertEqual(stats.recommend_grouped(25, cache_only=True), {})
        tencent_hero.assert_not_called()
        tencent_global.assert_not_called()

    def test_failed_cache_write_keeps_previous_revision(self):
        snapshot = {"seq": 20, "patch": "16.23", "heroes": {"25": self.aram}}
        with patch.object(stats, "_fetch_aramhex", return_value=snapshot):
            stats.fetch_all_mayhem(force=True)
        with patch.object(stats, "_fetch_aramhex", return_value={**snapshot, "seq": 21}), \
             patch.object(stats, "_write_cache", return_value=False):
            self.assertTrue(stats.fetch_all_mayhem(force=True)["refreshError"])
        self.assertEqual(stats._cached_aramhex()["seq"], 20)


class WinRateAdaptersTest(unittest.TestCase):
    def test_aramhex_pins_revision_and_verifies_checksum(self):
        import augment_sources as sources

        files = {
            "heroes.json": {"25": {"games": 10000, "wins": 5400, "win_rate": 0.54}},
            "hero_augments.json": {"25": {"1084": {"games": 3000, "wins": 1500}}},
            "augments.json": {"1084": {"rarity": "gold"}},
        }
        blobs = {name: json.dumps(data).encode() for name, data in files.items()}
        manifest = {
            "seq": 23, "patch": "16.23", "path": "patches/16.23/normal", "mode": "normal",
            "snapshot_at": "2026-12-01T18:00:00+08:00",
            "files": {name: {"sha256": hashlib.sha256(blob).hexdigest()} for name, blob in blobs.items()},
        }

        def download(url):
            if url.endswith("/main/latest.json"):
                return json.dumps(manifest).encode()
            self.assertIn("/data-v23/patches/16.23/normal/", url)
            return blobs[url.rsplit("/", 1)[-1]]

        with patch.object(sources, "_download", side_effect=download) as fetch:
            self.assertIsNone(sources.fetch_aramhex(23))
            self.assertEqual(fetch.call_count, 1)
            result = sources.fetch_aramhex()
            row = result["heroes"]["25"]["byTierFull"]["黄金"][0]
            self.assertEqual((row["games"], row["winRate"], row["baselineWinRate"]), (3000, 0.5, 0.54))
            blobs["heroes.json"] += b" "
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                sources.fetch_aramhex()

    def test_hexmayhem_uses_all_rounds_and_checks_hero(self):
        import augment_sources as sources

        row = {"id": 1084, "rarity": "gold", "wr": 49.48, "pr": 1.68, "n": 41243, "lift": -4.73}
        payload = json.dumps({"champId": 25, "all": [row], "stages": {"1": [{**row, "n": 8809}]}},
                             separators=(",", ":"))
        html = '<footer>Patch<!-- --> 16.23 (<!-- -->2026-11-29<!-- -->)</footer>'
        html += '<script>self.__next_f.push(' + json.dumps([1, payload]) + ')</script>'
        with patch.object(sources, "_download", return_value=html.encode()):
            result = sources.fetch_hexmayhem(25, "morgana")
            with self.assertRaises(ValueError):
                sources.fetch_hexmayhem(81, "ezreal")
        row = result["byTierFull"]["黄金"][0]
        self.assertEqual((row["games"], result["patch"]), (41243, "16.23"))
        self.assertAlmostEqual(row["winRate"], 0.4948)

    def test_aramhex_extracts_synergy_items_and_core_builds(self):
        import augment_sources as sources

        files = {
            "heroes.json": {"25": {"games": 10000, "wins": 5400, "win_rate": 0.54}},
            "hero_augments.json": {"25": {"1084": {"games": 3000, "wins": 1500}}},
            "augments.json": {"1084": {"rarity": "gold"}},
            "hero_augment_items.json": {
                "25": {
                    "1084": {
                        "baseline": {"games": 10000, "wins": 5000},
                        "items": [
                            {"item": "4646", "name": "风暴狂涌", "games": 500, "wins": 300, "low_sample": False},
                            {"item": "3089", "name": "灭世者的死亡之帽", "games": 200, "wins": 110, "low_sample": False},
                        ],
                    }
                }
            },
            "core_builds.json": {
                "25": [
                    {"items": ["2503", "4645", "3089"], "games": 1200, "win": 0.56, "pick": 0.12},
                    {"items": ["6655", "3089", "3135"], "games": 20, "win": 0.80, "pick": 0.01},
                ]
            },
        }
        blobs = {name: json.dumps(data).encode() for name, data in files.items()}
        manifest = {
            "seq": 24, "patch": "16.23", "path": "patches/16.23/normal", "mode": "normal",
            "snapshot_at": "2026-12-01T18:00:00+08:00",
            "files": {name: {"sha256": hashlib.sha256(blob).hexdigest()} for name, blob in blobs.items()},
        }

        def download(url):
            if url.endswith("/main/latest.json"):
                return json.dumps(manifest).encode()
            return blobs[url.rsplit("/", 1)[-1]]

        with patch.object(sources, "_download", side_effect=download):
            result = sources.fetch_aramhex()
        h25 = result["heroes"]["25"]
        self.assertEqual(h25["synergyItems"]["1084"][0]["itemId"], 4646)
        self.assertEqual(len(h25["coreBuilds"]), 1)
        self.assertEqual(h25["coreBuilds"][0]["items"], [2503, 4645, 3089])


if __name__ == "__main__":
    unittest.main()
