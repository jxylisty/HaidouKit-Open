#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import tempfile
import unittest

import updater


class TestUpdater(unittest.TestCase):
    def test_parse_and_compare_versions(self):
        self.assertEqual(updater.parse_version("v1.2.3"), (1, 2, 3))
        self.assertEqual(updater.parse_version("1.4"), (1, 4, 0))
        self.assertEqual(updater.parse_version("v2.0.0-beta.1"), (2, 0, 0))
        self.assertTrue(updater.is_newer("v1.0.1", "1.0.0"))
        self.assertTrue(updater.is_newer("v1.1.0", "1.0.9"))
        self.assertFalse(updater.is_newer("v1.0.0", "1.0.0"))
        self.assertFalse(updater.is_newer("v0.9.9", "1.0.0"))

    def test_check_update_and_cache(self):
        calls = []

        def fake_fetch():
            calls.append(1)
            return {
                "tag_name": "v1.2.0",
                "name": "HaidouKit Open v1.2.0",
                "html_url": "https://github.com/jxylisty/HaidouKit-Open/releases/tag/v1.2.0",
                "body": "新增功能说明",
            }

        with tempfile.TemporaryDirectory() as td:
            cache_p = os.path.join(td, "update_check.json")
            r1 = updater.check_for_update("1.0.0", cache_path=cache_p, fetcher=fake_fetch)
            self.assertTrue(r1["ok"])
            self.assertTrue(r1["hasUpdate"])
            self.assertFalse(r1["cached"])
            self.assertEqual(r1["latestVersion"], "v1.2.0")
            self.assertEqual(len(calls), 1)

            r2 = updater.check_for_update("1.0.0", cache_path=cache_p, fetcher=fake_fetch)
            self.assertTrue(r2["ok"])
            self.assertTrue(r2["cached"])
            self.assertTrue(r2["hasUpdate"])
            self.assertEqual(len(calls), 1)

            r3 = updater.check_for_update("1.0.0", cache_path=cache_p, force=True, fetcher=fake_fetch)
            self.assertFalse(r3["cached"])
            self.assertEqual(len(calls), 2)

    def test_network_error_safe(self):
        def boom():
            raise TimeoutError("timed out")

        r = updater.check_for_update("1.0.0", force=True, fetcher=boom)
        self.assertFalse(r["ok"])
        self.assertFalse(r["hasUpdate"])
        self.assertIn("timed out", r["error"])


if __name__ == "__main__":
    unittest.main()
