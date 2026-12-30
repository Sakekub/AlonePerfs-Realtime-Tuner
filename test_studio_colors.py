"""Color regression tests. UI edits must not re-grade the calibration map."""
from pathlib import Path
import tempfile
import unittest
import appearance
import settings_model
import studio_colors
from design_ui import map_ramp
from display_config import channel_color
from types import SimpleNamespace
from log_model import CHANNELS
from tuning_channels import PRIMARY
from log_viewer import LogViewer
from map_log import MapLog

class ThemeTests(unittest.TestCase):
    def test_first_run_map_identity(self):
        expected=("#000000","#0c1117","#17222d","#273341","#edf5fd","#9fb1c4","#1369bf","#43e1c0","#ff9985")
        prefs=appearance.track_studio()
        self.assertEqual(appearance.map_palette(prefs),expected)
        self.assertEqual(prefs["accent"],studio_colors.PRIMARY)
        self.assertEqual(prefs["trace_color"],"#F7FF36")
        self.assertEqual(prefs["heatmap"],"Spectrum")
        self.assertEqual(map_ramp("Spectrum"),((118,149,245),(88,209,230),(114,223,173),(248,224,117),(255,134,93)))
        self.assertEqual(appearance.map_palette(appearance.DEFAULT).accent,"#187db5")
        self.assertEqual(channel_color(prefs["channel_colors"],"rpm"),"#ffffff")

    def test_old_custom_settings(self):
        for accent in ("#187db5","#1369bf","#bb55aa"):
            p=appearance.normalize(dict(theme="Track Black",accent=accent,trace_color="#9937ac",
                                     heatmap="Warm",channel_colors={"map":"#f45fdc"}))
            self.assertEqual(appearance.map_palette(p).accent,accent)
            self.assertEqual(p["accent"],studio_colors.PRIMARY if accent!="#bb55aa" else accent)
            self.assertEqual(p["channel_colors"],{"map":"#f45fdc"})
            self.assertEqual(p["trace_color"],"#9937ac")
            self.assertEqual(p["heatmap"],"Warm")
            updated=settings_model.staged_preferences(p,{"accent":"#3456ff"})
            with tempfile.TemporaryDirectory() as d:
                path=Path(d)/"settings.json"
                appearance.save(updated,path)
                loaded=appearance.load(path)
            self.assertEqual(appearance.map_palette(p),appearance.map_palette(loaded))
            self.assertEqual(loaded["accent"],"#3456ff")

    def test_logging_uses_original_channel_colors(self):
        viewer=SimpleNamespace(app=SimpleNamespace(prefs=appearance.track_studio()),
                               data=SimpleNamespace(channels=CHANNELS,columns={}))
        expected={"rpm":"#ff891d","map":"#bc91ff","tps":"#40f572","iat":"#e3df48",
                  "ign":"#ff5858","lambda":"#ff6f9e","lambda_target":"#ff8eef",
                  "injector_pw":"#65ff9a","maf_voltage":"#bc61ff","maf":"#b576fa",
                  "stft":"#63cde9","speed":"#77bded","ect":"#ffa15e"}
        for key,channel in CHANNELS.items():
            with self.subTest(key=key):
                base=PRIMARY.get(key,key)
                self.assertEqual(LogViewer.color(viewer,key),expected.get(base,channel.color))
        for a,b in (("rpm","map"),("tps","iat"),("ign","knock"),("lambda","lambda_target"),("stft","ltft")):
            self.assertNotEqual(LogViewer.color(viewer,a),LogViewer.color(viewer,b))

    def test_linked_logs_keep_studio_colors_and_honor_overrides(self):
        viewer=SimpleNamespace(app=SimpleNamespace(prefs=appearance.track_studio()),
                               data=SimpleNamespace(channels=CHANNELS,columns={}))
        for key in ("rpm","map","lambda","afr","ign"):
            self.assertEqual(MapLog.color(viewer,key),"#549aff" if key in ("map","afr") else "#ffffff")
        viewer.app.prefs["channel_colors"]["rpm"]="#ba55cc"
        self.assertEqual(LogViewer.color(viewer,"rpm"),"#ba55cc")
        self.assertEqual(MapLog.color(viewer,"rpm"),"#ba55cc")

if __name__=="__main__":unittest.main()
