import ast
from pathlib import Path
import unittest

class OverlayOrbTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).with_name("HaidouKit.pyw")
        parsed = ast.parse(source.read_text(encoding="utf-8-sig"))
        fns = {
            n.name: n
            for n in parsed.body
            if isinstance(n, ast.FunctionDef) and n.name in ("overlay_dock_rect", "overlay_edge_collapse_side")
        }
        ns = {}
        exec(compile(ast.Module(body=list(fns.values()), type_ignores=[]), str(source), "exec"), ns)
        self.dock = ns["overlay_dock_rect"]
        self.edge_side = ns["overlay_edge_collapse_side"]

    def test_orb_is_square_scales_and_docks_left_or_right(self):
        area = (0, 40, 1920, 1000)
        self.assertEqual(self.dock((5, 70, 410, 600), area, 1, True), (10, 70, 56, 56))
        self.assertEqual(self.dock((1480, 100, 410, 600), area, 1.5, True), (1821, 100, 84, 84))
        self.assertEqual(self.dock((700, 100, 410, 600), area, 1, True, side="left"), (10, 100, 56, 56))
        self.assertEqual(self.dock((100, 100, 410, 600), area, 1, True, side="right"), (1854, 100, 56, 56))

    def test_no_snap_in_middle_and_small_snap_at_edges(self):
        area = (0, 0, 1600, 900)
        self.assertEqual(self.dock((500, 50, 410, 600), area, 1), (500, 50, 410, 600))
        self.assertEqual(self.dock((14, 50, 410, 600), area, 1), (0, 50, 410, 600))
        self.assertEqual(self.dock((1178, 12, 410, 600), area, 1), (1190, 12, 410, 600))

    def test_secondary_monitor_and_taskbar(self):
        self.assertEqual(self.dock((-1700, 1040, 410, 600), (-1920, 0, 1920, 1040), 1, True), (-1910, 974, 56, 56))

    def test_edge_collapse_side_triggers_and_ignores_normal_drag(self):
        area = (0, 0, 2560, 1368)
        self.assertEqual(self.edge_side(500, 615, area, 1.5, cursor_x=700), "")
        self.assertEqual(self.edge_side(-80, 615, area, 1.5, cursor_x=40), "left")
        self.assertEqual(self.edge_side(2030, 615, area, 1.5, cursor_x=2500), "right")
        self.assertEqual(self.edge_side(-40, 615, area, 1.5, cursor_x=2), "left")
        self.assertEqual(self.edge_side(-1975, 410, (-1920, 0, 1920, 1040), 1, cursor_x=-1910), "left")

if __name__ == "__main__":
    unittest.main()

