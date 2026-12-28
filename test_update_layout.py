import hashlib, io, shutil, tempfile, unittest
from unittest.mock import patch
from urllib import request
from pathlib import Path
import appearance, updater, workspace_layout as layout, update_worker
from ui_geometry import tuning_rectangles,telemetry_geometry

class UpdateTests(unittest.TestCase):
    def fixtures(self):
        tag="v9.5.0-build.1.1";name=updater.installer_name(updater.version_key(tag));data=b"installer"
        manifest=(hashlib.sha256(data).hexdigest()+"  "+name+"\n").encode()
        release={"tag_name":tag,"draft":False,"assets":[{"name":name,"id":1,"size":len(data)},{"name":"SHA256SUMS.txt","id":2,"size":len(manifest)}]}
        return tag,name,data,manifest,release
    def test_public_download_verified(self):
        tag,name,data,manifest,release=self.fixtures()
        with patch("updater._json",return_value=release),patch("updater._open",side_effect=[io.BytesIO(manifest),io.BytesIO(data)]) as op:
            path=updater.download(tag,name)
            try:
                self.assertEqual(path.read_bytes(),data)
                self.assertEqual(op.call_args_list[1].args[0],updater.RELEASES+"/download/"+tag+"/"+name)
            finally:shutil.rmtree(path.parent)
    def test_tamper_and_size_rejected(self):
        tag,name,data,manifest,release=self.fixtures()
        for payload in (b"tampered!",b"short"):
            with patch("updater._json",return_value=release),patch("updater._open",side_effect=[io.BytesIO(manifest),io.BytesIO(payload)]):
                with self.assertRaises(ValueError):updater.download(tag,name)
    def test_downgrade_rejected(self):
        with patch("updater.current_key",return_value=(9,5,0,2,1)):
            with self.assertRaises(ValueError):updater.download("v9.5.0-build.1.1","AlonePerfs_Realtime_Tuner_v9.5_Setup_x86.exe")
    def test_redirect_rejects_non_github(self):
        req=request.Request(updater.RELEASES)
        with self.assertRaises(RuntimeError):updater.AssetRedirect().redirect_request(req,None,302,"",{},"https://example.com/a")
        with self.assertRaises(RuntimeError):updater.AssetRedirect().redirect_request(req,None,302,"",{},"http://github.com/a")
    def test_worker_rejects_tampered(self):
        tag,name,data,manifest,release=self.fixtures()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);setup=root/name;setup.write_bytes(data)
            (root/"AlonePerfs_Realtime_Tuner.exe").touch();(root/"Uninstall.exe").touch()
            update_worker.validate(setup,hashlib.sha256(data).hexdigest(),root)
            with self.assertRaises(ValueError):update_worker.validate(setup,"0"*64,root)
class LayoutTests(unittest.TestCase):
    def test_layout_cycle_wrap(self):
        p=appearance.normalize(appearance.DEFAULT)
        self.assertEqual(layout.cycle_page(p,-1),"Full table")
        self.assertEqual(layout.cycle_page(p,1),"Datalog")
        end=appearance.normalize(layout.page_preferences(p,"Full table"))
        self.assertEqual(layout.cycle_page(end,1),"Tuning")
    def test_custom_and_named_layout_survive_switching(self):
        custom=layout.PRESETS["Datalog"]
        p=appearance.normalize({**appearance.DEFAULT,"workspace":custom,"active_page":"Custom",
                                "workspace_profiles":{"Track":layout.PRESETS["Dyno"]}})
        self.assertEqual(layout.page_names(p),list(layout.PRESETS)+["Custom","Track"])
        self.assertEqual(layout.cycle_page(p,1),"Track")
        p=appearance.normalize(layout.page_preferences(p,"Track"))
        self.assertEqual(p["workspace"],layout.PRESETS["Dyno"])
        p=appearance.normalize(layout.page_preferences(p,"Tuning"))
        self.assertEqual(p["custom_workspace"],custom)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"preferences.json";appearance.save(p,path);p=appearance.load(path)
        p=appearance.normalize(layout.page_preferences(p,"Custom"))
        self.assertEqual(p["workspace"],custom)
        self.assertEqual(p["active_page"],"Custom")
        self.assertIsNone(layout.page_preferences(p,"Missing"))
    def test_presets(self):
        for name,value in layout.PRESETS.items():self.assertEqual(layout.normalize(value),value,name)
    def test_collapse_explorer(self):
        p=layout.PRESETS["Tuning"];result=layout.collapse_explorer(p)
        self.assertIsNone(result["explorer"]);self.assertEqual(result["map"],[0,0,19,8]);self.assertEqual(result["graph"],[0,8,19,4])
        self.assertEqual(p["explorer"],[0,0,4,12]);self.assertIsNotNone(layout.normalize(result))
        self.assertEqual(layout.collapse_explorer(layout.PRESETS["Full table"]),layout.PRESETS["Full table"])
    def test_collisions_and_bounds(self):
        p=layout.PRESETS["Tuning"]
        self.assertIsNone(layout.move(p,"map",[0,0,15,8]))
        self.assertIsNone(layout.move(p,"map",[4,0,6,8]))
        self.assertIsNone(layout.move(p,"map",None))
        self.assertIsNone(layout.move(p,"graph",[4,9,15,4]))
        self.assertIsNotNone(layout.move(p,"explorer",None))
    def test_responsive_runtime(self):
        for w,h in ((270,750),(1800,150),(1100,60),(190,150)):
            rects=telemetry_geometry(w,h,12)
            self.assertEqual(len(rects),12)
            for x,y,cw,ch in rects:
                self.assertGreaterEqual(ch,66)
                self.assertGreater(cw,0)
                self.assertLessEqual(x+cw,w)
            self.assertFalse(any(layout.overlap(a,b) for i,a in enumerate(rects) for b in rects[i+1:]))
    def test_three_column_tuning(self):
        for w,h in ((1920,850),(1440,650),(1150,480)):
            panes=[r for r in tuning_rectangles(w,h,appearance.DEFAULT).values() if r]
            self.assertEqual(len(panes),4)
            self.assertFalse(any(layout.overlap(a,b) for i,a in enumerate(panes) for b in panes[i+1:]))
            self.assertTrue(all(x>=0 and y>=0 and x+cw<=w and y+ch<=h for x,y,cw,ch in panes))
    def test_legacy_layout_migration(self):
        legacy={**appearance.DEFAULT,"layout_revision":1,"workspace":layout.PRESETS["Datalog"]}
        got=appearance.normalize(legacy)
        self.assertIsNone(got["workspace"]);self.assertEqual(got["workspace_profiles"]["Previous layout"],legacy["workspace"])
        self.assertEqual(got["active_page"],"Tuning")
    def test_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"pref.json";p=layout.PRESETS["Datalog"]
            appearance.save({**appearance.DEFAULT,"workspace":p,"workspace_profiles":{"Track":p},"telemetry_signals":["rpm","map"],"auto_install":True},path)
            got=appearance.load(path)
            self.assertEqual(got["workspace"],p);self.assertEqual(got["workspace_profiles"],{"Track":p})
            self.assertEqual(got["telemetry_signals"],["rpm","map"]);self.assertTrue(got["auto_install"])
if __name__=="__main__":unittest.main()
