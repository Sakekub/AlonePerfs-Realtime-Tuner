"""Driver selection, worker bindings and USB adapter simulation. No hardware calls."""
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock,patch
import passthru as pt
import j2534 as j
from ecu_reader import IsoReadPort
from bench_probe import BenchPort

SM=pt.Driver("sm2","Scanmatik - SM2 USB",r"C:\Program Files (x86)\Scanmatik\smj2534.dll",True)
OP=pt.Driver("openport","Tactrix Openport 2.0",r"C:\Windows\SysWOW64\op20pt32.dll")

class AdapterTests(TestCase):
    def test_registry_view(self):
        reg=Mock(HKEY_LOCAL_MACHINE=99,KEY_READ=1,KEY_WOW64_32KEY=512)
        reg.OpenKey.side_effect=lambda parent,name,zero,access:nullcontext(name)
        end=OSError(0,"No more data",None,259)
        end.winerror=259
        reg.EnumKey.side_effect=[SM.name,OP.name,end]
        reg.QueryValueEx.side_effect=lambda key,value: ((SM.path if key==SM.name else OP.path) if value=="FunctionLibrary" else key,1)
        self.assertEqual(list(pt.registered(reg)),[SM,OP])
        self.assertTrue(all(c.args[3]==513 for c in reg.OpenKey.call_args_list))

    def test_registry_errors_propagate(self):
        reg=Mock(HKEY_LOCAL_MACHINE=99,KEY_READ=1,KEY_WOW64_32KEY=512)
        reg.OpenKey.return_value=nullcontext("root")
        denied=PermissionError("Access denied")
        denied.winerror=5
        reg.EnumKey.side_effect=denied
        with self.assertRaises(PermissionError):
            list(pt.registered(reg))

    def test_recognition(self):
        for name in ["Scanmatik - SM2 USB","SM2PRO","Scanmatik 2 Pro","Scanmatik - SM 2 USB","SM2 Pro USB"]:
            self.assertEqual(pt.identify(name,name,r"C:\Vendor\driver.dll").family,"sm2")
        for name in ["Scanmatik - SM3 USB","Scanmatik - SM2 Bluetooth A1000","SM2 Wi-Fi","SM2 BT"]:
            self.assertIsNone(pt.identify(name,name,SM.path))
        for path in ["fake.dll",r"\\server\files\smj2534.dll",r"C:\..\test.dll",r"C:\bad.exe"]:
            self.assertIsNone(pt.identify(SM.name,SM.name,path))
        self.assertIsNone(pt.identify("Other","Generic CAN",r"C:\Vendor\other.dll"))

    def test_both_and_missing(self):
        with patch.object(pt,"x86_file",return_value=True):
            self.assertEqual(pt.resolve("auto",[SM,OP]),OP)
            self.assertEqual(pt.resolve("auto",[SM]),SM)
            self.assertEqual(pt.resolve("sm2",[OP,SM]),SM)
            self.assertEqual(pt.resolve("openport",[SM,OP]),OP)
            with self.assertRaisesRegex(OSError,"SM2"):pt.resolve("sm2",[OP])
            with self.assertRaisesRegex(OSError,"Openport"):pt.resolve("openport",[SM])

    def test_saved_selection_is_a_family_only(self):
        with TemporaryDirectory() as d, patch("appearance.program_directory",return_value=Path(d)), patch.object(pt,"_choice",None):
            self.assertEqual(pt.selection(),"auto")
            pt.remember("sm2")
            pt._choice=None
            self.assertEqual(pt.selection(),"sm2")
            with self.assertRaises(ValueError):pt.remember("file.dll")
            pt.preference_file().write_text('{"adapter":"malformed.dll"}')
            pt._choice=None
            self.assertEqual(pt.selection(),"auto")

    def test_architecture(self):
        with TemporaryDirectory() as d:
            file=Path(d)/"test.dll"
            for machine,ok in [(b"\x4c\x01",True),(b"\x64\x86",False),(b"",False)]:
                file.write_bytes(b"MZ"+bytes(58)+bytes([64,0,0,0])+b"PE\0\0"+machine)
                self.assertEqual(pt.x86_file(file),ok)

    def test_sm2_raw_can_and_iso(self):
        api=Mock()
        for name in ("Open","Close","Connect","Disconnect","StartMsgFilter","ReadMsgs","WriteMsgs","GetLastError"):
            getattr(api,"PassThru"+name).return_value=0
        with patch.object(pt,"_choice","sm2"),patch.object(pt,"installed",return_value=[OP,SM]),patch.object(pt,"x86_file",return_value=True),patch.object(pt.C,"WinDLL",create=True,return_value=api) as load:
            for key in ("can11","can29_11"):
                t=j.TRANSPORTS[key]
                def receive(channel,buf,count,timeout):
                    packet=t.rx.to_bytes(4,"big")+bytes.fromhex("04410c0c80000000")
                    m=buf._obj
                    m.ProtocolID=j.CAN
                    m.RxStatus=j.EXTENDED if t.extended else 0
                    m.DataSize=len(packet)
                    m.Data[:len(packet)]=packet
                    count._obj.value=1
                    return 0
                api.PassThruReadMsgs.side_effect=receive
                port=j.J2534(t)
                self.assertEqual(port.read_pid(12,2),b"\x0c\x80")
                self.assertEqual(api.PassThruConnect.call_args.args[1:4],(5,256 if t.extended else 0,500000))
                port.close()
            port=IsoReadPort()
            self.assertEqual(api.PassThruConnect.call_args.args[1:4],(6,0,500000))
            port.close()
            port=BenchPort()
            port.close()
            self.assertEqual(load.call_count,4)
            self.assertTrue(all(call.args==(SM.path,) for call in load.call_args_list))
            self.assertEqual(api.PassThruClose.call_count,4)
            self.assertEqual(api.PassThruDisconnect.call_count,4)

    def test_device_failure_never_opens_other_adapter(self):
        api=Mock()
        api.PassThruOpen.return_value=8
        with patch.object(pt,"_choice","sm2"),patch.object(pt,"installed",return_value=[OP,SM]),patch.object(pt,"x86_file",return_value=True),patch.object(pt.C,"WinDLL",create=True,return_value=api) as load:
            with self.assertRaisesRegex(OSError,"PassThruOpen"):j.J2534(j.TRANSPORTS["can11"])
            load.assert_called_once_with(SM.path)
            api.PassThruConnect.assert_not_called()
