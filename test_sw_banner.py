"""Exercise the compact live header without a display or adapter."""
import unittest
from unittest.mock import Mock
from desktop import Desktop
from honda_scan import identify,description


class SoftwareNumberBanner(unittest.TestCase):
    def setUp(self):
        self.ui=Mock()
        self.ui.jtrace.active=False
        self.ui.ws.tune_source=None

    def show(self,scan):
        detail=description(scan)+" · 17 core · 0 REF" if scan else "Scanning"
        Desktop.update_connection_banner(self.ui,"live",detail,scan)
        return self.ui.set_banner.call_args.args[2]

    def test_exact_number_and_detailed_notice(self):
        number="37805-RNA-J040"
        scan=identify("can29",(),application=number)
        self.assertEqual(self.show(scan),number)
        self.assertEqual(self.show(identify("can29_11",("37805-RNA-Y730",))),"37805-RNA-Y730")
        detail=Desktop.live_notice(self.ui,description(scan))
        for field in ("18DA10F1","18DAF110","F181"):self.assertIn(field,detail)

    def test_no_stale_number(self):
        self.show(identify("can29",(),application="37805-RNA-J040"))
        for scan in (None,{},identify("can29",()),identify("can29",("37805-RNA-Y330",),application="37805-RNA-J040")):
            self.assertEqual(self.show(scan),"—")
        Desktop.update_connection_banner(self.ui,"error","Connection lost")
        self.assertEqual(self.ui.set_banner.call_args.args[2],"Connection lost")

    def test_separate_draft(self):
        self.ui.ws.tune_source="Fresh ORI"
        self.ui.ws.name="Other project"
        self.assertEqual(self.show(identify("can29",(),application="37805-RNA-J040")),"37805-RNA-J040")
        self.assertIn("Other project",Desktop.live_notice(self.ui,"Connected"))
