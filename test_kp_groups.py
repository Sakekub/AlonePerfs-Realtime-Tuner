"""Group membership, order, search and original indices for both KP encodings."""
from dataclasses import replace
from io import BytesIO
import struct
import unittest
from unittest.mock import Mock
from zipfile import ZipFile, ZIP_DEFLATED
import zlib

import kp_import as kp
import kp_ui
from test_kp_import import sample


def grouped(version):
    raw = sample(version)
    start = raw.index(b"PK\x03\x04")
    payload = bytearray(zlib.decompress(raw[start+36:], -15))
    # Two maps with the same title, in the reverse order of their folders.
    marker = struct.pack("<6I",4,2,2,2,10,2)
    struct.pack_into("<I",payload,payload.index(marker)+20,17)
    z = BytesIO()
    with ZipFile(z,"w",compression=ZIP_DEFLATED) as archive:
        archive.writestr("intern",payload)
    modern = version == 859
    data = bytearray(raw[:start]+z.getvalue()+bytes(20 if modern else 12))
    data.extend(struct.pack("<I",3))
    for key,label in ((2,b"Fuel"),(9,b"Empty"),(17,b"Air")):
        data.extend(struct.pack("<III",key,0,len(label))+label)
        if modern:
            length = 51 if key == 9 else 61
            data.extend(bytes(13)+struct.pack("<I",length)+bytes(length+29))
        else:
            data.extend(bytes(22))
    struct.pack_into("<I",data,20,len(data))
    return data


class GroupTests(unittest.TestCase):
    def test_directory_order_and_duplicate_map_names(self):
        for version in (292,859):
            pack = kp.parse(grouped(version))
            self.assertEqual(pack.folders,((2,"Fuel"),(9,"Empty"),(17,"Air")))
            self.assertEqual(pack.groups(),(kp.Group(2,"Fuel",(1,)),kp.Group(17,"Air",(0,))))
            self.assertEqual(pack.groups(" fUeL "), (kp.Group(2,"Fuel",(1,)),))
            self.assertEqual(pack.groups("001")[0].indices,(0,))
            self.assertEqual(pack.groups("curve"),pack.groups())
            self.assertEqual(pack.groups("Empty"),())

    def test_missing_and_damaged_optional_directory(self):
        self.assertEqual(kp.parse(sample()).groups(),(kp.Group(2,"Group 2",(0,1)),))
        raw = grouped(859)
        struct.pack_into("<I",raw,raw.index(b"Fuel")-4,999999)
        pack = kp.parse(raw)
        self.assertEqual(pack.groups(),(kp.Group(17,"Group 17",(0,)),kp.Group(2,"Group 2",(1,))))

    def test_duplicate_folder_labels_keep_distinct_ids(self):
        pack = replace(kp.parse(grouped(292)),folders=((2,"Same"),(17,"Same")))
        self.assertEqual([g.indices for g in pack.groups("same")],[(1,),(0,)])
        for parent in ("","kp_group"):
            tree = Mock()
            kp_ui.populate(tree,parent,pack,pack.groups(),{17})
            inserts = tree.insert.call_args_list
            self.assertEqual([c.kwargs["iid"] for c in inserts],["kp_folder_2","kp1","kp_folder_17","kp0"])
            self.assertEqual(inserts[0].args[0],parent)
            self.assertFalse(inserts[0].kwargs["open"])
            self.assertTrue(inserts[2].kwargs["open"])
            self.assertEqual(inserts[3].args[0],"kp_folder_17")
        self.assertEqual(kp_ui.map_index("kp0"),0)
        self.assertIsNone(kp_ui.map_index("kp_folder_17"))
