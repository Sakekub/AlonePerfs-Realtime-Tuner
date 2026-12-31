"""Native validated tables and existing MapPack aliases remain coherent."""
import unittest
from dataclasses import replace
import struct,json,hashlib
import bin_export,kp_import,kp_editor,speed_density
from test_j040_mod_axes import sample,load
from test_kp_import import sample as kp_sample
from unittest.mock import patch

class AllTableTests(unittest.TestCase):
    def test_native_ignition_lambda_edit_every_table(self):
        w=load(sample());expected=bytearray(w.raw)
        for i,m in enumerate(w.maps):
            w.choose(i)
            self.assertTrue(w.editable("offline","idle"))
            self.assertTrue(w.editable("hardware","idle"))
            self.assertFalse(w.editable("hardware","live"))
            fmt=">H" if i<2 else ">B"
            v=struct.unpack_from(fmt,expected,m.offset)[0]
            delta=.1 if i<2 else 1
            w.edit("plus",delta,"offline","idle")
            struct.pack_into(fmt,expected,m.offset,v+1)
        self.assertEqual(bin_export.prepare(w).image,expected)
        copy=load(sample())
        copy.restore_draft(json.loads(json.dumps(w.draft())),"offline","idle")
        self.assertEqual(bin_export.prepare(copy).image,expected)
        again=load(expected)
        for i,m in enumerate(again.maps):
            again.choose(i)
            self.assertTrue(again.editable("offline","idle"))
            self.assertEqual(m.cells,w.maps[i].cells)
    def test_lambda_alias_and_legacy_draft(self):
        b=sample()
        start=load(b).maps[2].offset
        b[start:start+200]=bytes([147])*200
        w=load(b)
        p=kp_import.parse(kp_sample())
        e=replace(p.maps[0],address=w.maps[2].offset,cols=20,rows=10,width=1,order=1,
                  factor=128,offset=0,inverse=True,signed=False)
        p=replace(p,maps=(e,))
        binding=kp_editor.attach(w,p)
        w.choose(2)
        w.edit("plus",1,"offline","idle")
        self.assertEqual(w.maps[binding.targets[0]].kp_codec.raw(w.maps[binding.targets[0]].cells[0]),w.active.cells[0])
        doc=w.draft()
        doc["changes"]=[c for c in doc["changes"] if c["map"].startswith("kp_")]
        copy=load(b);kp_editor.attach(copy,p)
        copy.restore_draft(doc,"offline","idle")
        self.assertEqual(bin_export.prepare(w).image,bin_export.prepare(copy).image)
    def test_sd_mask_only_known_data(self):
        b=sample()
        struct.pack_into(">20H",b,0x7ec50,*range(500,2500,100))
        struct.pack_into(">20H",b,0x7ec78,*range(1000,21000,1000))
        w=load(b)
        masked=speed_density.edited_digest(w)
        with patch.dict(speed_density.EDITED_DIGESTS,{w.name:masked}):
            speed_density.attach(w)
            self.assertTrue(w.sd_model)
            self.assertTrue(w.editable("hardware","idle"))
            self.assertFalse(w.editable("hardware","live"))
            w.edit("plus",.001,"hardware","idle")
            out=bin_export.prepare(w).image
            again=load(out)
            self.assertTrue(again.sd_model)
            self.assertEqual(again.active.cells,w.active.cells)
            altered=bytearray(out);altered[0x90000]^=1
            self.assertFalse(load(altered).sd_model)
