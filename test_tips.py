"""Headless checks for the Tips examples and contextual shortcuts."""
import unittest
from tips_ui import TIPS, TOPICS, TipsWindow, start_topic, Practice, heat


class TipTests(unittest.TestCase):
    def test_topics_are_navigable(self):
        self.assertEqual(len(TOPICS),6)
        self.assertEqual(len(set(TOPICS)),len(TOPICS))
        for tip in TIPS:
            self.assertTrue(callable(getattr(TipsWindow,"draw_"+tip.key)))
            self.assertEqual(len(tip.lines),2)
            self.assertTrue(any("\u0e00"<=s<="\u0e7f" for s in tip.title))

    def test_workspace_suggestions(self):
        for page in ("Fuel Log","Ignition Log","Logging"):
            self.assertEqual(start_topic(page,"Split"),"log")
        self.assertEqual(start_topic("Fuel","3D"),"surface")
        self.assertEqual(start_topic("Ignition","2D"),"table")
        self.assertEqual(start_topic("Fuel","3D",empty=True),"ori")

    def test_switch_feedback_is_local_to_one_window(self):
        d=Practice()
        self.assertIsNone(d.response("dtc"))
        d.toggle(1)
        self.assertEqual(d.off,[False,True])
        self.assertIn("SD",d.response("dtc"))
        d.set_both(True)
        self.assertEqual(d.off,[True,True])
        self.assertIn("ORI",d.response("dtc"))
        d.toggle(1)
        self.assertEqual(d.off,[True,False])
        self.assertEqual(Practice().off,[False,False])
        d.set_both(False)
        self.assertIsNone(d.response("dtc"))

    def test_examples_report_changes_only_in_their_topic(self):
        d=Practice()
        d.cell=None
        self.assertIn("18",d.response("table"))
        self.assertIsNone(d.response("log"))
        d.paused=True
        self.assertTrue(d.response("log"))
        self.assertIsNone(d.response("dtc"))

    def test_rotated_surface(self):
        d=Practice()
        d.move_point(0,1)
        self.assertEqual(d.point,(4,7))
        d.yaw+=180
        d.move_point(0,1)
        self.assertEqual(d.point,(4,6))
        for _ in range(20):d.move_point(1,0)
        self.assertEqual(d.point,(0,6))
        self.assertEqual(heat(-1),heat(0))
        self.assertEqual(heat(2),heat(1))

    def test_graph_envelope_and_point_readout(self):
        for i in range(91):
            rpm,pressure=Practice.log_at(i)
            self.assertTrue(900<=rpm<=7000)
            self.assertTrue(0<=pressure<=110)
        self.assertGreater(Practice.log_at(45)[0],Practice.log_at(0)[0])
