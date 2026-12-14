import os
import tempfile
import time
import unittest
from unittest.mock import patch

import balance_buffs as bb


SAMPLE_RAW = {
    "_gamePatch": "26.24",
    "103": {
        "id": 103,
        "name": "Ahri",
        "stats": {
            "aram": {
                "dmg_dealt": 1.0,
                "dmg_taken": 0.9,
                "healing": 1.1,
                "ability_haste": 10,
            },
            "ar": {
                "dmg_dealt": 0.95,
            },
        },
    },
    "202": {
        "id": 202,
        "name": "Jhin",
        "stats": {
            "aram": {
                "dmg_dealt": 0.9,
                "dmg_taken": 1.05,
            }
        },
    },
    "1": {
        "id": 1,
        "name": "Annie",
        "stats": {
            "aram": {
                "dmg_dealt": 0.95,
                "dmg_taken": 0.9,
            }
        },
    },
}


class BalanceBuffsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cache_file = os.path.join(tmp.name, "balance_buffs.json")
        p1 = patch.object(bb, "CACHE_PATH", cache_file)
        p2 = patch.object(bb, "_MEM_CACHE", None)
        p1.start()
        p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)

    def test_polarity_formatting_and_neutral_skip(self):
        with patch.object(bb, "_download_balance", return_value=SAMPLE_RAW):
            bb.refresh(force=True)

        ahri = bb.get_buffs(103, "aram")
        self.assertEqual(ahri["patch"], "26.24")
        self.assertEqual(ahri["mode"], "aram")
        self.assertEqual(ahri["bias"], "buff")
        keys = [it["key"] for it in ahri["items"]]
        self.assertEqual(keys, ["dmg_taken", "healing", "ability_haste"])
        self.assertEqual(ahri["items"][0]["text"], "-10%")
        self.assertTrue(ahri["items"][0]["isBuff"])
        self.assertEqual(ahri["items"][1]["text"], "+10%")
        self.assertEqual(ahri["items"][2]["text"], "+10")

    def test_bias_classification_and_mode_normalization(self):
        with patch.object(bb, "_download_balance", return_value=SAMPLE_RAW):
            bb.refresh(force=True)

        self.assertEqual(bb.get_buffs(202, "kiwi")["bias"], "nerf")
        self.assertEqual(bb.get_buffs(1, "aram")["bias"], "mixed")
        self.assertEqual(bb.get_buffs(999, "aram")["bias"], "neutral")

        arena_ahri = bb.get_buffs(103, "cherry")
        self.assertEqual(arena_ahri["mode"], "ar")
        self.assertEqual(arena_ahri["bias"], "nerf")
        self.assertEqual(arena_ahri["items"][0]["text"], "-5%")

    def test_cache_roundtrip_and_patch_getter(self):
        with patch.object(bb, "_download_balance", return_value=SAMPLE_RAW):
            bb.refresh(force=True)
        with patch.object(bb, "_MEM_CACHE", None):
            self.assertEqual(bb.patch(), "26.24")
            self.assertEqual(bb.get_buffs(202)["items"][0]["text"], "-10%")


if __name__ == "__main__":
    unittest.main()
