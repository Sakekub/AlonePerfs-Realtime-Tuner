import io, tempfile, unittest
from pathlib import Path
from zipfile import ZipFile
import appearance
from log_model import LogData, pixel_runs
from timeplot import auto_layout,group,normalize_groups,plot_lanes
from map_surface import SurfaceMesh

class PlotTests(unittest.TestCase):
    def test_recorded_channels_only(self):
        keys=("rpm","map","iat","tps","lambda_target","lambda","injector_pw","ign","maf_voltage")
        groups=auto_layout(keys)
        self.assertEqual([g["keys"] for g in groups],[["rpm","map"],["injector_pw"],["ign"],["tps","iat"],["lambda","lambda_target"],["maf_voltage"]])
        self.assertEqual(auto_layout(["iat"]),[group(["iat"])])
        self.assertEqual(auto_layout([]),[])

    def test_size_and_limits_roundtrip(self):
        overlay=dict(size=1.55,keys=["rpm","map"],ranges={"rpm":[0,8000],"map":"file"})
        prefs={"log_layouts":{"Track":[overlay,group(["rpm"])]},"log_layout":"Track"}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"prefs.json"
            appearance.save(prefs,path)
            saved=appearance.load(path)
        self.assertEqual(saved["log_layout"],"Track")
        self.assertEqual(saved["log_layouts"],prefs["log_layouts"])
        lanes=plot_lanes(prefs["log_layouts"]["Track"],510,15)
        self.assertEqual(lanes,[(0,310),(310,510)])
        self.assertEqual(normalize_groups([dict(size=999,keys=["map","map","bogus"],ranges={"map":[2,0]})]),[group(["map"])])

    def test_bad_prefs(self):
        prefs=appearance.normalize({"log_layout":12,"log_layouts":{"Auto":[],"Broken":2}})
        self.assertEqual((prefs["log_layout"],prefs["log_layouts"]),("Auto",{}))

    def test_csv_inside_zip_never_extracts_members(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"timeplot.zip"
            content="time_ms,RPM,MAP (kPa),TIMING,Injector Pulse (TOUT),Target Lambda (CMDEQRAT),MAF Voltage (AFM)\n0,1100,32,6,3.5,1.03,0.61\n250,1400,47,9,4.8,1,0.77\n"
            with ZipFile(p,"w") as z:
                z.writestr("runs/run.csv",content)
                z.writestr("extra.bin","x")
            data=LogData.from_zip(p,"runs/run.csv")
            self.assertEqual(data.duration,.25)
            self.assertEqual(data.columns["injector_pw"],[3.5,4.8])
            self.assertEqual(data.columns["lambda_target"],[1.03,1])
            self.assertEqual(data.columns["maf_voltage"],[.61,.77])
            self.assertFalse((p.parent/"runs").exists())
            with self.assertRaises(ValueError):LogData.from_zip(p,"extra.bin")

    def test_cached_reduction_and_gaps(self):
        data=LogData()
        for i in range(5000):data.append({"rpm":100 if i==3351 else 45 if i!=3500 else None},i/100)
        data.append({"rpm":25},60)
        a=data.plot_runs("rpm",30,62,(0,0,300,100),0,100)
        self.assertTrue(any(y==0 for run in a for x,y in run))
        self.assertEqual(len(a),3)
        self.assertEqual(a,pixel_runs(data.times,data.columns["rpm"],30,62,(0,0,300,100),low=0,high=100))
        self.assertEqual(data.plot_runs("rpm",52,58,(0,0,300,100),0,100),[])
        data.append({"rpm":42},61)
        self.assertEqual(len(data.plot_runs("rpm",60,62,(0,0,300,100),0,100)[0]),2)

    def test_rotation_preserves_mesh_and_holes(self):
        values=list(range(400));values[32]=None
        mesh=SurfaceMesh(values,20,20)
        old=mesh.project(800,400)
        new=mesh.project(800,400,235,52,1.4)
        self.assertNotEqual(new["order"],old["order"])
        self.assertEqual(len(old["faces"]),357)
        for frame in (old,new):
            self.assertNotIn((1,12),frame["points"])
            for index,(_,v) in zip(frame["order"],frame["faces"]):
                self.assertEqual(mesh.faces[index][1],v)
