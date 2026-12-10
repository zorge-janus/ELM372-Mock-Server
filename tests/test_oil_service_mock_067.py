"""Only offline synthetic protocol fixtures; never connects to a vehicle."""
import unittest
from test_espace_065 import make,reply,setup
from espace_synthetic import frames,identity

class OilServiceMockTests(unittest.TestCase):
    def session(self,suffix):
        e=make("espace_067_service_reset_"+suffix);setup(e);reply(e,"10C0")
        return e
    def test_success_and_reset_does_not_change_config_or_odometer(self):
        e=self.session("ok")
        cfg=reply(e,"2111");odo=reply(e,"2118")
        self.assertEqual(reply(e,"2119"),frames(bytes.fromhex("61190000")))
        self.assertEqual(reply(e,"3B192710"),frames(bytes.fromhex("7B19")))
        self.assertEqual(reply(e,"3B1A0C"),frames(bytes.fromhex("7B1A")))
        self.assertEqual(reply(e,"2119"),frames(bytes.fromhex("61192710")))
        self.assertEqual(reply(e,"211A"),frames(bytes.fromhex("611A0C")))
        reply(e,"ATPC");setup(e);reply(e,"10C0")
        self.assertEqual(reply(e,"2119"),frames(bytes.fromhex("61192710")))
        self.assertEqual(reply(e,"211A"),frames(bytes.fromhex("611A0C")))
        self.assertEqual(reply(e,"2111"),cfg);self.assertEqual(reply(e,"2118"),odo)
    def test_second_write_rejected(self):
        e=self.session("rejected")
        self.assertEqual(reply(e,"3B192710"),frames(bytes.fromhex("7B19")))
        self.assertEqual(reply(e,"3B1A0C"),frames(bytes.fromhex("7F3B22")))
        self.assertEqual(reply(e,"2119"),frames(bytes.fromhex("61192710")))
        self.assertEqual(reply(e,"211A"),frames(bytes.fromhex("611A06")))
    def test_lost_ack_applied(self):
        e=self.session("lost_ack")
        self.assertEqual(reply(e,"3B192710"),"NO DATA")
        self.assertEqual(reply(e,"2119"),frames(bytes.fromhex("61192710")))
        self.assertEqual(reply(e,"211A"),frames(bytes.fromhex("611A06")))
    def test_positive_ack_not_readback(self):
        e=self.session("mismatch")
        self.assertEqual(reply(e,"3B192710"),frames(bytes.fromhex("7B19")))
        self.assertEqual(reply(e,"2119"),frames(bytes.fromhex("6119270F")))
    def test_absent_and_wrong_identity(self):
        for case in ("absent","wrong_identity"):
            e=self.session(case)
            self.assertEqual(reply(e,"3B192710"),frames(bytes.fromhex("7F3B31")))
            self.assertEqual(e.espace.service_writes,[])
        e=self.session("wrong_identity")
        self.assertNotEqual(reply(e,"2180"),frames(identity("51")))
    def test_never_general_writes(self):
        e=self.session("ok")
        for c in ("3B190000","3B1A00"):
            self.assertEqual(reply(e,c),frames(bytes.fromhex("7F3B31")))
        for c in ("3B11111E","3B18000000","310200","14FF00"):
            self.assertEqual(reply(e,c),"?")
        e=make("espace_067_service_preview");setup(e);reply(e,"10C0")
        self.assertEqual(reply(e,"3B192710"),"?")
