import unittest
from elm_mock import Elm,read_scenario,list_scenarios,FaultPlan,InjectedDisconnect
from espace_synthetic import PROFILE,identity,frames

def make(name="espace_065_seven_ecus",fault=None):
    e=Elm({"ecus":{}},speed=0,scenario=read_scenario(name),fault_plan=fault)
    e.reply("ATE0")
    return e
def reply(e,c):return e.reply(c).decode().strip("\r\n>")
def setup(e,rate="8"):
    for c in ("ATPC","ATSP"+rate,"ATH1","ATCAF1","ATSH743","ATCRA763"):
        if reply(e,c)!="OK":raise AssertionError(c)
def kwp(e,address):
    for c in ("ATPC","ATSP5","ATH0","ATSH81"+address+"F1"):reply(e,c)
    return reply(e,"ATFI")
class EspaceTests(unittest.TestCase):
    def test_kwp_six_and_absent_option(self):
        e=make()
        for a in PROFILE:
            if a=="51":continue
            self.assertEqual(kwp(e,a),"BUS INIT: OK")
            self.assertEqual(reply(e,"2180"),identity(a).hex(" ").upper())
        self.assertEqual(kwp(e,"0E"),"BUS INIT: ERROR")
        self.assertEqual(reply(e,"2180"),"NO DATA")
    def test_can_cluster_session_and_multiframe(self):
        e=make();setup(e)
        self.assertEqual(reply(e,"2180"),"763 03 7F 21 22")
        self.assertEqual(reply(e,"10C0"),"763 02 50 C0")
        self.assertEqual(reply(e,"2180"),frames(identity("51")))
        self.assertTrue(reply(e,"2112").startswith("763 10 2F 61 12"))
        self.assertEqual(reply(e,"17FF00"),"763 02 57 00")
        self.assertEqual(reply(e,"3B11"),"?")
        setup(e,"6");self.assertEqual(reply(e,"2180"),"NO DATA")
    def test_noise_absent_short_negative(self):
        for suffix in ("noise","absent","short","negative"):
            name="espace_065_cluster_"+suffix
            self.assertIn(name,list_scenarios())
            e=make(name);setup(e);reply(e,"10C0")
            out=reply(e,"2112")
            if suffix=="noise":self.assertTrue(out.startswith("731 "))
            elif suffix=="absent":self.assertEqual(out,"NO DATA")
            elif suffix=="short":self.assertEqual(out,"763 04 61 12 00 00")
            else:self.assertEqual(out,"763 03 7F 21 31")
    def test_disconnect_once(self):
        fault=FaultPlan(1);e=make(fault=fault);setup(e);reply(e,"10C0")
        with self.assertRaises(InjectedDisconnect):reply(e,"2180")
        e=make(fault=fault);setup(e);reply(e,"10C0")
        self.assertEqual(reply(e,"2180"),frames(identity("51")))
