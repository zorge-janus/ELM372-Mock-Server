"""Synthetic engine scenario checks, no real vehicle identifiers or frames."""
import unittest
from elm_mock import Elm, read_scenario

class EngineCoreTests(unittest.TestCase):
    def make(self,name):
        e=Elm({"ecus":{"7A":{},"01":{"2193":[{"raw":"61 93 01","ms":0}]}}},0,
              scenario=read_scenario("engine_"+name))
        for c in ("ATE0","ATSP5","ATSH817AF1","ATFI"):
            e.reply(c)
        return e
    def test_loss(self):
        e=self.make("communication_lost")
        self.assertIn(b"61 80",e.reply("2180"))
        self.assertIn(b"NO DATA",e.reply("21AA"))
        e.reply("ATPC");e.reply("ATFI")
        self.assertIn(b"NO DATA",e.reply("21AA"))
    def test_recovery(self):
        e=self.make("communication_recovery")
        for _ in range(4):self.assertIn(b"NO DATA",e.reply("21AA"))
        e.reply("ATPC");e.reply("ATFI")
        self.assertIn(b"61 AA",e.reply("21AA"))
        self.assertIn(b"57 00",e.reply("17FF00"))
    def test_invalid_mapping(self):
        e=self.make("invalid_mapping")
        self.assertEqual(bytes.fromhex(e.reply("2180").decode().split("\r")[0])[7],35)
    def test_unsupported(self):
        e=self.make("unsupported_parameter")
        self.assertIn(b"7F 21 31",e.reply("21B1"))
        self.assertIn(b"61 B2",e.reply("21B2"))
        self.assertIn(b"?",e.reply("3B0100"))
        self.assertIn(b"NO DATA",e.reply("2181"))
        e.reply("ATS0")
        self.assertIn(b"7F2131",e.reply("21B1"))
    def test_low_voltage(self):
        e=self.make("low_battery_voltage")
        self.assertIn(b"11.0V",e.reply("ATRV"))
    def test_other_ecu_preserved(self):
        e=self.make("communication_lost")
        e.reply("ATPC");e.reply("ATSH8101F1");e.reply("ATFI")
        self.assertIn(b"61 93 01",e.reply("2193"))

if __name__=="__main__":
    unittest.main()
