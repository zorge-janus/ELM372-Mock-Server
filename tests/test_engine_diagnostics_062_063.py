import unittest
from engine_synthetic import CASES,encode_frame
from elm_mock import Elm,read_scenario,list_scenarios

def frame(c,case,t):
    return bytes.fromhex(encode_frame(c,case,t))
def val(b,pos,signed=False):
    return int.from_bytes(b[pos-1:pos+1],"big",signed=signed)
class SyntheticDiagnosticsTests(unittest.TestCase):
    def test_inventory_and_lengths(self):
        for case in CASES:
            self.assertIn("engine_"+case,list_scenarios())
            self.assertEqual(read_scenario("engine_"+case)["engine_case"],case)
            for c in ("21A9","21AA","21AB","21AC","21B0","21B1","21B2","21B3","21B4"):
                for t in (0,6,25,48,100,310):
                    b=frame(c,case,t)
                    self.assertEqual(len(b),26);self.assertEqual(b[:2],bytes.fromhex("61"+c[2:]))
    def test_imbalance_and_pilot(self):
        b=frame("21B4","injector_imbalance",0)
        self.assertEqual([val(b,p,True) for p in (19,21,23,25)],[-200,-100,400,-100])
        self.assertEqual(val(frame("21B1","pilot_zero_duration",0),7),0)
        self.assertEqual(val(frame("21B1","pilot_unknown_status",0),9),0x1234)
    def test_rail_and_air(self):
        b=frame("21B2","rail_deviation",0)
        self.assertEqual(val(b,5)-val(b,3),600)
        b=frame("21B2","rail_deviation",25)
        self.assertEqual(val(b,5)-val(b,3),-500)
        b=frame("21B3","egr_boost_deviation",0)
        self.assertLess(val(b,5),val(b,3))
        b=frame("21B0","egr_boost_deviation",0)
        self.assertLess(val(b,15),val(b,13))
    def test_profile_phases(self):
        self.assertEqual([val(frame("21AA","static_rpm",t),15) for t in (0,20,40,60,80)],[900,1000,1500,2000,900])
        self.assertEqual([val(frame("21AA","cold_start",t),15) for t in (0,6,9)],[0,230,950])
        self.assertEqual(val(frame("21AA","road",30),17),5500)
        self.assertGreater(val(frame("21A9","warm_up",310),3),val(frame("21A9","warm_up",0),3))
        self.assertLess(val(frame("21A9","electrical_load",25),19),val(frame("21A9","electrical_load",0),19))
        self.assertEqual(val(frame("21AA","synchronization_loss",0),19),0)
    def test_emulator_read_only_and_other_ecu(self):
        e=Elm({"ecus":{"01":{"2193":[{"raw":"61 93 01","ms":0}]}}},0,scenario=read_scenario("engine_normal"))
        for c in ("ATE0","ATSP5","ATSH817AF1","ATFI"):e.reply(c)
        self.assertIn(b"61 AA",e.reply("21AA"))
        self.assertIn(b"NO DATA",e.reply("21FF"))
        self.assertIn(b"?",e.reply("3B0100"))
        e.reply("ATPC");e.reply("ATSH8101F1");e.reply("ATFI")
        self.assertIn(b"61 93 01",e.reply("2193"))
