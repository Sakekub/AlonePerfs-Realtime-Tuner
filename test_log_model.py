import csv,tempfile,unittest
from pathlib import Path
from log_model import LogData,pixel_runs,view_range
class LogModelTests(unittest.TestCase):
    def test_recorded_and_missing(self):
        log=LogData.from_records([{"_t":10,"rpm":900,"source":"simulation"},{"_t":10.5,"map":45,"source":"simulation"},{"_t":11,"rpm":1500,"source":"simulation"}])
        self.assertEqual(log.times,[0,.5,1]);self.assertEqual(log.columns["rpm"],[900,None,1500]);self.assertEqual(log.columns["map"],[None,45,None])
        self.assertEqual(log.stats("rpm",0,1),(900,1500,1200));self.assertEqual(log.nearest(.8),2);self.assertEqual(log.source,"Simulation")
    def test_append_and_reject_time(self):
        log=LogData();log.append_record({"_t":8,"rpm":1000});log.append_record({"_t":8.2,"rpm":2000})
        self.assertEqual(log.count,2)
        with self.assertRaises(ValueError):log.append_record({"_t":7,"rpm":9})
    def test_csv_current_legacy_and_import(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"log.csv"
            p.write_text("stamp,source,rpm,map,lambda,elapsed_s\n2026-01-01T00:00:00Z,ecu_obd,1000,45,,0\n2026-01-01T00:00:01Z,ecu_obd,2000,,0.9,0.125\n",encoding="utf-8")
            d=LogData.from_csv(p);self.assertEqual(d.duration,.125);self.assertEqual(d.columns["lambda"],[None,.9])
            p.write_text("stamp,Engine Speed [rpm],Fuel Pressure [kPa]\n2026-01-01T00:00:00Z,1000,350\n2026-01-01T00:00:01Z,2000,360\n",encoding="utf-8")
            d=LogData.from_csv(p);self.assertEqual(d.duration,1);self.assertEqual(d.columns["fuel_pressure"],[350,360])
            p.write_text("rpm,map\n1000,40\n",encoding="utf-8")
            with self.assertRaises(ValueError):LogData.from_csv(p)
    def test_peaks_gaps(self):
        times=[i*.001 for i in range(1000)];values=[50]*1000;values[555]=100;values[600]=None
        paths=pixel_runs(times,values,0,1,(0,0,100,100),low=0,high=100)
        self.assertEqual(len(paths),2);self.assertTrue(any(y==0 for path in paths for x,y in path));self.assertLess(sum(map(len,paths)),400)
        self.assertEqual(len(pixel_runs([0,1,10],[1,2,3],0,10,(0,0,100,100),low=0,high=10)),2)
    def test_ranges(self):
        self.assertEqual(view_range(10,12,3),(7,10));self.assertEqual(view_range(10,-1,3),(0,3))
        self.assertEqual(view_range(10,3,20),(0,10))
if __name__=="__main__":unittest.main()
