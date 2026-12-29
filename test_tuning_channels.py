"""Tuning signal selection, named exports and opt-in profile decoding."""
import csv
import io
import time
import unittest
from unittest.mock import patch

from can_parameters import HONDA,STANDARD
from display_config import METRIC_BY_KEY,SERIES_BY_KEY
from honda_channels import apply_profile,validate_profile
from honda_scan import identify
from logger_session import Session
from log_model import LogData
from record_store import rows as export_rows
from timeplot import auto_layout
from tuning_channels import GROUPS,TUNING_KEYS,display_sample


def read_csv(*rows):
    stream=io.StringIO()
    csv.writer(stream).writerows(rows)
    stream.seek(0)
    return LogData.from_stream(stream,"test.csv")


class TuningChannels(unittest.TestCase):
    def test_named_channels(self):
        names={
            "Injector Pulse Width (TOUT) (ms)":"injector_pw","Injector Duty Cycle (%)":"injector_duty",
            "Knock Retard (°)":"knock","Knock Count":"knock_count","Lambda Target":"lambda_target",
            "MAP Sensor Voltage (V)":"map_voltage","MAF Sensor Voltage (V)":"maf_voltage",
            "Accelerator Pedal Position (%)":"app_d","VTC Actual Angle (°)":"vtc_actual",
            "VTC Target Angle (°)":"vtc_target","Fuel Pressure (kPa)":"fuel_pressure",
            "Gear Position":"gear","AT/CVT Input Speed":"trans_input","AT/CVT Output Speed":"trans_output",
            "Lock-up Status":"lockup","VTEC Active":"vtec_active",
        }
        data=read_csv(["time",*names],[0,*range(1,17)])
        self.assertEqual(data.columns,{v:[i] for i,v in enumerate(names.values(),1)})
        self.assertEqual(len(GROUPS["Tuning"]),12)
        self.assertEqual(set(names.values())-set(TUNING_KEYS),set())
        self.assertTrue(set(TUNING_KEYS)<=METRIC_BY_KEY.keys())
        self.assertTrue(set(TUNING_KEYS)-{"loop"}<=SERIES_BY_KEY.keys())
        self.assertFalse(any(k.startswith("h_") for k in TUNING_KEYS))

    def test_honda_scaled_with_sparse_duplicates(self):
        data=read_csv(["time_ms","rpm","H.2610:NE (rpm)","H.2610:TOUT (ms)","ign","H.2610:IG (deg)",
                       "H.2612:VTS","H.2662:KNRTD (deg)","H.2611:CMDEQRAT","H.2610:AFM (V)","H.2612:NGP"],
                      [0,700,"",3.2,10,"",1,2.5,.88,1.9,2],
                      [100,850,900,4.0,11,"",0,1.5,.89,2.1,3])
        self.assertEqual(data.columns["rpm"],[None,900])
        self.assertEqual(data.columns["ign"],[10,11])
        self.assertEqual(data.origins["ign"],"ign")
        self.assertEqual(data.columns["injector_duty_est"],[None,3])
        self.assertEqual(data.columns["vtec_solenoid"],[1,0])
        self.assertNotIn("vtec_active",data.columns)
        self.assertEqual(data.columns["knock"],[2.5,1.5])
        self.assertEqual(data.columns["lambda_target"],[.88,.89])
        self.assertEqual(data.columns["maf_voltage"],[1.9,2.1])
        self.assertEqual(data.columns["gear"],[2,3])
        self.assertAlmostEqual(data.duration,.1)

    def test_no_implicit_units_or_equivalence(self):
        data=read_csv(["time","rpm","H.2610:TOUT","MAP Sensor Voltage (mV)","Fuel pressure (psi)"],
                      [0,2000,600,900,45])
        self.assertEqual(data.columns,{"rpm":[2000]})
        sample=display_sample({"h_da10_vtec":1,"h_da10_knock_control":0.8,"cmd_equiv":1,"h_da10_vtc_duty":39})
        for k in ("vtec_active","knock","knock_count","lambda_target","vtc_actual","vtc_target"):
            self.assertNotIn(k,sample)
        self.assertEqual(sample["vtec_solenoid"],1)
        self.assertEqual(sample["knock_control"],.8)
        self.assertNotIn("afr",display_sample({"h_da10_afr":14,"h_fd_da11_afr":15}))

    def test_duty_append_and_measured_priority(self):
        r={"_t":1,"rpm":3000,"injector_pw":4,"source":"ecu_obd"}
        data=LogData.from_records([r])
        data.append_record(dict(r,_t=2,rpm=6000))
        self.assertEqual(data.columns["injector_duty_est"],[10,20])
        self.assertNotIn("injector_duty_est",r)
        self.assertNotIn("injector_duty_est",display_sample(dict(r,injector_duty=15)))
        self.assertNotIn("injector_duty_est",display_sample(dict(r,rpm=0)))
        data=LogData.from_records([r,dict(r,_t=2,injector_duty=14)])
        self.assertEqual(data.columns["injector_duty"],[None,14])
        self.assertNotIn("injector_duty_est",data.columns)
        data=read_csv(*export_rows([dict(r,knock_count=10,lockup=1)]))
        self.assertEqual(data.columns["lockup"],[1])
        self.assertEqual(data.columns["knock_count"],[10])
        self.assertEqual(data.columns["injector_duty_est"],[10])

    def test_capability_formats_and_layout(self):
        self.assertAlmostEqual(STANDARD[0x49].decode(b"\xff")["app_d"],100)
        self.assertEqual(STANDARD[0xa].decode(b"\x64")["fuel_pressure"],300)
        for pid,key in ((0x24,"o2_eq_v_1"),(0x34,"o2_eq_i_1")):
            sample=STANDARD[pid].decode(b"\x80\0\x10\0")
            self.assertEqual(display_sample(sample)["lambda"],1.)
            self.assertEqual(auto_layout(sample)[0]["keys"],[key])
        self.assertEqual(auto_layout(["ign","knock"])[0]["keys"],["ign","knock"])


class ProfileTest(unittest.TestCase):
    def setUp(self):
        # Artificial fixtures only. The offsets and software ID do not describe a car.
        self.q=next(q for q in HONDA["da10"] if q.code==0x2610)
        self.scan=identify("can29",("37805-XXX-X000",))
        self.spec=dict(request=self.q.id,offset=0,size=2,endian="big",factor=.1,bias=0,unit="ms",invalid=[65535])
        self.p=dict(schema="didis-honda-channels-v1",software_id="37805-XXX-X000",tx="18DA10F1",
                    evidence="synthetic test",signals={"injector_pw":self.spec})

    def test_never_add_request_or_decode_ambiguous_identity(self):
        existing=[self.q]
        for scan in (dict(self.scan,tx="18DA11F1"),dict(self.scan,software_id="37805-XXX-X001"),
                     dict(self.scan,manual_conflict=True),dict(self.scan,identity_error="multiple")):
            self.assertIs(apply_profile(existing,scan,self.p)[0],existing)
        only_obd=[STANDARD[12]]
        self.assertIs(apply_profile(only_obd,self.scan,self.p)[0],only_obd)
        self.assertIs(apply_profile(existing,self.scan,None)[0],existing)

    def test_signed_endian_switch_and_missing_data(self):
        signals=self.p["signals"]
        signals["vtec_active"]=dict(self.spec,offset=2,size=1,mask=4,factor=1,unit="0/1",invalid=[])
        signals["vtc_actual"]=dict(self.spec,offset=3,endian="little",signed=True,unit="°")
        signals["gear"]=dict(self.spec,offset=100,unit="gear")
        qs,_=apply_profile([self.q],self.scan,self.p)
        self.assertEqual([q.id for q in qs],[self.q.id])
        payload=b"\x00\x19\x04\xf6\xff".ljust(self.q.length,b"\0")
        values=qs[0].decode(payload)
        self.assertEqual((values["injector_pw"],values["vtec_active"],values["vtc_actual"]),(2.5,1,-1))
        self.assertNotIn("gear",values)
        self.assertNotIn("injector_pw",qs[0].decode(b"\xff"*self.q.length))
        self.assertNotIn("injector_pw",self.q.decode(payload))
        self.assertTrue(self.q.decode(payload).items()<=values.items())

    def test_reject_invalid_offsets_unknown_requests_or_unreviewed_scale(self):
        for change in (dict(request="222610_DA11"),dict(request="unsupported"),dict(offset=-1),dict(factor=0),
                       dict(size=3),dict(invalid=[-1]),dict(mask=2),dict(factor=float("nan")),dict(unit="s")):
            with self.assertRaises(ValueError):
                validate_profile(dict(self.p,signals={"injector_pw":dict(self.spec,**change)}))
        for bad in (dict(evidence=""),dict(software_id="X000"),dict(signals={"vtec_active":dict(self.spec,mask=3)})):
            with self.assertRaises(ValueError):validate_profile(dict(self.p,**bad))

    def test_session_uses_existing_enabled_response(self):
        class Port:
            path="test"
            def __init__(self,t):self.t=t
            def close(self):pass
            def read_pid(self,p,n):return bytes(n)
            def read_calids(self,stop):return ("37805-XXX-X000",)
            def configure_honda(self,profiles):self.profiles=profiles
            def read_honda(self,module,did):return b"\x00\x19"+bytes(52)
        with patch("logger_session.J2534",Port):
            s=Session()
            s.channel_profile=self.p
            s.start("can29",match_engine=True)
            try:
                end=time.monotonic()+2
                while time.monotonic()<end and "injector_pw" not in s.snapshot()["data"]:time.sleep(.01)
                state=s.snapshot()
                self.assertEqual(state["phase"],"live",state["message"])
                self.assertEqual(state["data"]["injector_pw"],2.5)
                self.assertEqual(set(state["inventory"]),{"010C",*(q.id for q in HONDA["da10"])})
            finally:s.disconnect();s.worker.join(2)
