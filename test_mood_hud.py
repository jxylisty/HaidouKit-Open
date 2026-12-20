import unittest
from types import SimpleNamespace
from unittest.mock import patch

import HaidouKit5 as hk
import mood_hud as mh


class MoodHudTest(unittest.TestCase):
    def test_evaluate_streak_thresholds(self):
        self.assertIsNone(mh.evaluate_streak(0))
        self.assertIsNone(mh.evaluate_streak(-2, loss_threshold=3))
        self.assertIsNone(mh.evaluate_streak(3, win_threshold=4))

        tilt = mh.evaluate_streak(-3, loss_threshold=3)
        self.assertEqual(tilt["mood"], "tilt")
        self.assertIn("3 连败", tilt["title"])
        self.assertTrue(len(tilt["subtitle"]) > 0)

        heavy = mh.evaluate_streak(-5, loss_threshold=3)
        self.assertEqual(heavy["mood"], "tilt")
        self.assertIn("5 连败", heavy["title"])

        hot = mh.evaluate_streak(4, win_threshold=4)
        self.assertEqual(hot["mood"], "hot")
        self.assertIn("4 连胜", hot["title"])

    def test_evaluate_streak_every_win_and_kda(self):
        w1 = mh.evaluate_streak(1, win_threshold=4, every_win=True, kda_text="亚索 12/2/16")
        self.assertEqual(w1["mood"], "win")
        self.assertEqual(w1["badge"], "WIN")
        self.assertIn("本局胜利", w1["title"])
        self.assertTrue(w1["subtitle"].startswith("亚索 12/2/16 · "))

        w2 = mh.evaluate_streak(2, win_threshold=4, every_win=True)
        self.assertEqual(w2["mood"], "win")
        self.assertEqual(w2["badge"], "2W")
        self.assertIn("2 连胜", w2["title"])

        w4 = mh.evaluate_streak(4, win_threshold=4, every_win=True, kda_text="金克丝 16/4/19")
        self.assertEqual(w4["mood"], "hot")
        self.assertEqual(w4["badge"], "4W")
        self.assertTrue(w4["subtitle"].startswith("金克丝 16/4/19 · "))

    def test_render_hud_rgba_produces_valid_image(self):
        for mood, title in (("tilt", "血压监测 · 3 连败"), ("hot", "手感火热 · 5 连胜")):
            img = mh.render_hud_rgba(396, 74, mood, title, "测试副标题文案", scale=2)
            self.assertEqual(img.mode, "RGBA")
            self.assertEqual(img.size, (396, 74))
            alpha_extrema = img.getchannel("A").getextrema()
            self.assertGreater(alpha_extrema[1], 180)

        for mood, title in (("win", "漂亮拿下 · 本局胜利"), ("hot", "手感火热 · 5 连胜"), ("tilt", "血压监测 · 3 连败")):
            img_lg = mh.render_hud_rgba(540, 116, mood, title, "亚索 12/2/16 · 漂亮！这把发挥稳健", scale=2, badge="WIN", sheen_pos=0.5)
            self.assertEqual(img_lg.mode, "RGBA")
            self.assertEqual(img_lg.size, (540, 116))
            self.assertGreater(img_lg.getchannel("A").getextrema()[1], 200)

    def test_compute_rect_client_anchoring(self):
        client_rc = (480, 270, 2080, 1170)  # 1600x900 LoL client
        xc, yc = mh._compute_rect("client_center", 540, 116, pad=24, target_rect=client_rc)
        self.assertEqual(xc, 480 + (1600 - 540) // 2)
        self.assertEqual(yc, 270 + int(round(900 * 0.16)))

        xt, yt = mh._compute_rect("client_top", 540, 116, pad=24, target_rect=client_rc)
        self.assertEqual(xt, 480 + (1600 - 540) // 2)
        self.assertEqual(yt, 270 + int(round(900 * 0.045)))

    def test_maybe_notify_respects_enabled_flag(self):
        with patch.object(mh, "show_banner") as show:
            self.assertIsNone(mh.maybe_notify_streak(-4, enabled=False))
            show.assert_not_called()

            res = mh.maybe_notify_streak(-4, enabled=True, position="top_center")
            self.assertEqual(res["mood"], "tilt")
            show.assert_called_once()

    def test_bridge_set_mood_hud_and_sync_signature(self):
        api = hk.BridgeAPI()
        with patch.object(hk, "_save_json"):
            res = api.set_mood_hud(True, position="client_center", every_win=True)
        self.assertTrue(res["ok"])
        self.assertEqual(res["mood_hud_pos"], "client_center")
        self.assertTrue(res["mood_hud_every_win"])

        with patch.object(hk, "_save_json"):
            res2 = api.set_mood_hud(True, position="client_top", every_win=False)
        self.assertEqual(res2["mood_hud_pos"], "client_top")
        self.assertFalse(res2["mood_hud_every_win"])

        sync_calls = []

        class FakeHS:
            data = {"selfPuuid": "p1"}

            def sync_summoner_history(self, core_arg, puuid=None, count=20, region="HN1", assets_mod=None, tag=None):
                sync_calls.append((puuid, count, region, assets_mod))
                return {"ok": True}

            def build_profile(self, puuid, assets_mod=None, asset_url_fn=None, limit=500, *, compact=False):
                return {
                    "summary": {"streak": 1},
                    "matches": [{"gameId": "g999", "heroName": "亚索", "kills": 10, "deaths": 2, "assists": 14}],
                }

        api.me = {"puuid": "p1"}
        api._last_mood_game_id = "g998"
        api.cfg["region"] = "HN1"
        api.cfg["mood_hud_every_win"] = True

        class ImmediateThread:
            def __init__(self, target=None, daemon=None):
                self._target = target

            def start(self):
                self._target()

        with patch.object(hk.HS, "get", return_value=FakeHS()), \
             patch.object(hk.core, "find_lcu", return_value=(1234, "tok")), \
             patch.object(hk.time, "sleep"), \
             patch.object(hk.threading, "Thread", ImmediateThread), \
             patch.object(mh, "maybe_notify_streak") as notify:
            api._check_mood_hud_async()

        self.assertEqual(len(sync_calls), 1)
        self.assertEqual(sync_calls[0][0], "p1")
        self.assertEqual(sync_calls[0][1], 10)
        notify.assert_called_once()
        kwargs = notify.call_args.kwargs
        self.assertTrue(kwargs["every_win"])
        self.assertEqual(kwargs["kda_text"], "亚索 10/2/14")


if __name__ == "__main__":
    unittest.main()
