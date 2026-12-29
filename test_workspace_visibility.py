import tempfile
import unittest
from pathlib import Path
import appearance
import settings_model
import workspace_layout as layout


class WorkspaceVisibilityTests(unittest.TestCase):
    def test_upgrade_and_corrupt_data(self):
        old=appearance.normalize({})
        self.assertEqual(layout.page_names(old),list(layout.PRESETS))
        self.assertTrue(old["show_workspace_button"])
        for value in (None,"Fuel",{},[None,"Removed",["bad"]]):
            self.assertEqual(appearance.normalize({"hidden_workspaces":value})["hidden_workspaces"],[])
        damaged=appearance.normalize({"hidden_workspaces":list(layout.PRESETS)})
        self.assertEqual(layout.page_names(damaged),["Tuning"])

    def test_hidden_pages_skip_both_directions(self):
        p=appearance.normalize({"hidden_workspaces":["Datalog","Fuel","Full table","Fuel"]})
        self.assertEqual(layout.cycle_page(p,1),"Ignition")
        self.assertEqual(layout.cycle_page(p,-1),"Wide map")
        self.assertEqual(layout.cycle_page(p,1,lambda name:name=="Logging"),"Logging")
        self.assertIsNone(layout.cycle_page(p,-1,lambda name:False))
        p=layout.page_preferences(p,"Fuel")
        self.assertNotIn("Fuel",layout.page_names(p))
        self.assertEqual(layout.cycle_page(p,-1),"Tuning")
        self.assertEqual(layout.cycle_page(p,1),"Ignition")

    def test_save_and_restore_profiles(self):
        p=appearance.normalize({**appearance.DEFAULT,"active_page":"Custom",
            "workspace":layout.PRESETS["Dyno"],"workspace_profiles":{"Bench":layout.PRESETS["Tuning"]},
            "hidden_workspaces":["Custom","Bench","Logging"],"show_workspace_button":False})
        p=appearance.normalize(layout.page_preferences(p,"Ignition"))
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"settings.json"
            appearance.save(settings_model.staged_preferences(p,{"theme":"Light"}),path)
            saved=appearance.load(path)
        self.assertFalse(saved["show_workspace_button"])
        self.assertEqual(saved["hidden_workspaces"],["Logging","Custom","Bench"])
        self.assertNotIn("Bench",layout.page_names(saved))
        self.assertEqual(saved["custom_workspace"],layout.PRESETS["Dyno"])
        self.assertEqual(saved["workspace_profiles"]["Bench"],layout.PRESETS["Tuning"])
        self.assertEqual(layout.page_names({**saved,"hidden_workspaces":[]}),list(layout.PRESETS)+["Custom","Bench"])
        self.assertNotIn("Bench",appearance.normalize({**saved,"workspace_profiles":{}})["hidden_workspaces"])

    def test_only_one_visible(self):
        p=appearance.normalize({"hidden_workspaces":[n for n in layout.PRESETS if n!="Logging"]})
        self.assertEqual(layout.cycle_page(p,-1),"Logging")
        p=layout.page_preferences(p,"Logging")
        self.assertEqual(layout.cycle_page(p,1),"Logging")
        self.assertEqual(layout.cycle_page(p,-1),"Logging")
