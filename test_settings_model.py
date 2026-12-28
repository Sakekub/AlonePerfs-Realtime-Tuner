import unittest,copy
import appearance,settings_model,workspace_layout
from font_style import SPORT,table_spec,font_spec
class SettingsTests(unittest.TestCase):
    def test_appearance_preserves_custom(self):
        base=appearance.normalize({**appearance.DEFAULT,"active_page":"Custom","workspace":workspace_layout.COMPACT_TUNE_PRESET})
        orig=copy.deepcopy(base);out=settings_model.staged_preferences(base,{"theme":"Light","cell_font":11})
        self.assertEqual(base,orig);self.assertEqual(out["workspace"],base["workspace"])
        self.assertEqual(out["theme"],"Light");self.assertEqual(out["cell_font"],11)
    def test_layout_reset_retains_custom(self):
        base=appearance.normalize({**appearance.DEFAULT,"active_page":"Custom","workspace":workspace_layout.COMPACT_TUNE_PRESET})
        out=settings_model.staged_preferences(base,{"sidebar":False,"plot_position":"Top","telemetry_width":330})
        self.assertIsNone(out["workspace"]);self.assertEqual(out["custom_workspace"],base["workspace"])
        self.assertEqual(out["active_page"],"Tuning");self.assertFalse(out["sidebar"])
        r=settings_model.preview_rectangles(out);self.assertIsNone(r["explorer"]);self.assertEqual(r["graph"][1],0);self.assertEqual(r["telemetry"][2],330)
    def test_default_staging_preserves_unrelated_profiles(self):
        base=appearance.normalize({**appearance.DEFAULT,"honda_profiles":["fd_da11"],"auto_update":False,"workspace_profiles":{"Track":workspace_layout.COMPACT_TUNE_PRESET}})
        out=settings_model.staged_preferences(base,settings_model.defaults())
        self.assertEqual(out["workspace_profiles"],base["workspace_profiles"]);self.assertEqual(out["honda_profiles"],base["honda_profiles"]);self.assertFalse(out["auto_update"])
    def test_font_roles(self):
        self.assertEqual(font_spec(16),(SPORT,16,"bold italic"));self.assertEqual(table_spec(10),(SPORT,10,"italic"))
