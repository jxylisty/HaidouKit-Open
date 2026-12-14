import unittest
from unittest.mock import patch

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

    def test_render_hud_rgba_produces_valid_image(self):
        for mood, title in (("tilt", "血压监测 · 3 连败"), ("hot", "手感火热 · 5 连胜")):
            img = mh.render_hud_rgba(396, 74, mood, title, "测试副标题文案", scale=2)
            self.assertEqual(img.mode, "RGBA")
            self.assertEqual(img.size, (396, 74))
            alpha_extrema = img.getchannel("A").getextrema()
            self.assertGreater(alpha_extrema[1], 180)

    def test_maybe_notify_respects_enabled_flag(self):
        with patch.object(mh, "show_banner") as show:
            self.assertIsNone(mh.maybe_notify_streak(-4, enabled=False))
            show.assert_not_called()

            res = mh.maybe_notify_streak(-4, enabled=True, position="top_center")
            self.assertEqual(res["mood"], "tilt")
            show.assert_called_once()


if __name__ == "__main__":
    unittest.main()
