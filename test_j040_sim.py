import unittest
from unittest.mock import patch
import struct
import j040_trace as jt
from desktop_model import Workspace
from j040_sim import IgnitionSim,encode

class LocalRam(unittest.TestCase):
    def setUp(self):
        self.source=struct.pack(">400H",*range(1,401))
        self.sim=IgnitionSim(self.source)
    def test_roundtrip(self):
        for key,i in [('ignA',0),('ignB',200)]:
            values=[x/10 for x in range(i+1,i+201)]
            self.sim.apply({key:values})
            self.assertEqual([self.sim.read(key,c) for c in range(200)],values)
        self.assertEqual(self.sim.revision,0)
        self.sim.apply({'ignB':[40.1]*200})
        self.assertEqual(self.sim.edited,(0,200))
        self.assertEqual(self.sim.read('ignB',199),40.1)
        self.assertEqual(self.sim.read('ignA',199),20)
        self.assertEqual(self.sim.original,self.source)
        self.assertEqual(encode([37.1]*200),bytes.fromhex("0173")*200)
    def test_rejects_whole_batch(self):
        for bad in (0.33,float("nan"),-1,6553.6,None,True):
            with self.assertRaises(ValueError):self.sim.apply({'ignA':[0.5]*200,'ignB':[bad]*200})
        with self.assertRaises(ValueError):self.sim.apply({'ignLive':[2]*200})
        with self.assertRaises(ValueError):self.sim.apply({'ignA':[2]*201})
        for c in (-1,200):
            with self.assertRaises(ValueError):self.sim.read("ignB",c)
        self.assertEqual(self.sim.revision,0)
        self.assertEqual(self.sim._memory,self.source)
        self.sim._memory[2]^=1
        self.assertFalse(self.sim.verify())
        with self.assertRaises(ValueError):self.sim.apply({'ignB':[10]*200})
    def test_workspace(self):
        ws=Workspace()
        with self.assertRaises(ValueError):ws.start_ram_sim('offline','idle')
        jt.open_live(ws)
        tables=jt.maps()
        tables.insert(1,jt.ignition(0,range(1,201),0))
        tables.insert(2,jt.ignition(1,range(201,401),400))
        with patch.object(jt,"maps",return_value=tables):jt.attach_original(ws,self.source)
        with self.assertRaises(ValueError):ws.start_ram_sim('hardware','live')
        with self.assertRaises(ValueError):ws.start_ram_sim('offline','idle')
        ws.choose(1)
        mode=('offline','idle')
        with patch.object(IgnitionSim,'from_workspace',return_value=self.sim):ws.start_ram_sim(*mode)
        self.assertFalse(ws.editable('hardware','live'))
        ws.edit("plus",.1,*mode)
        self.assertEqual(self.sim.read('ignA',0),.2)
        ws.choose(2)
        ws.paste_text("30.0\t30.1",*mode)
        self.assertEqual(self.sim.edited,(1,2))
        doc=ws.draft()
        ws.reset_ram_sim()
        self.assertEqual(self.sim.edited,(0,0))
        ws.revert(*mode)
        self.assertEqual(ws.draft(),doc)
        self.assertEqual(self.sim.edited,(1,2))
        ws.reset_ram_sim()
        ws.restore_draft(doc,*mode)
        self.assertEqual(self.sim.read('ignB',1),30.1)
        self.assertEqual(self.sim.edited,(1,2))
        ws.close_bin()
        self.assertIsNone(ws.ram_sim)


class CsvReplay(unittest.TestCase):
    def test_local_playback(self):
        from io import StringIO
        from log_model import LogData
        from j040_sim import Replay
        log=LogData.from_stream(StringIO("time,rpm,map\n8,1000,40\n9,3000,80\n10,0,100\n11,,40\n12,9000,20\n"),"fixture")
        replay=Replay(log,100)
        self.assertEqual(replay.position(100,0,True)[0],(3,3))
        self.assertIsNone(replay.position(100,100,True)[0])
        replay.toggle(100.5)
        self.assertEqual(replay.position(104,0,True)[0],(3,3))
        replay.toggle(105.5)
        self.assertEqual(replay.position(106,0,True)[0],(6,11))
        self.assertIsNone(replay.position(106,0,False)[0])
        for stamp in (107,108,109):self.assertIsNone(replay.position(stamp,0,True)[0])
        with self.assertRaises(ValueError):Replay(LogData.from_stream(StringIO("time,rpm\n1,1000\n"),"fixture"),0)
