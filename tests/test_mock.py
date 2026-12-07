import unittest
from unittest.mock import patch
import tempfile
import json
from pathlib import Path

from dataset import load_dataset
from elm_mock import TrafficLog, serve_stream, Elm, FaultPlan, InjectedDisconnect, list_scenarios, read_scenario

class MockProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=load_dataset()

    def setUp(self):
        self.elm=Elm(self.data, speed=0, scenario=read_scenario("climate_ddt_0456"))

    def send(self, command):
        return self.elm.reply(command).decode("ascii")

    def initialize(self, addr):
        self.send("ATSP5")
        self.send("ATSH81"+addr+"F1")
        self.assertIn("BUS INIT: OK",self.send("ATFI"))

    def test_scans_all_seven_ecus(self):
        self.send("ATZ")
        self.send("ATE0")
        for addr in ("01","2C","29","26","7A","12","0D"):
            self.initialize(addr)
            self.assertIn("61 80",self.send("2180"))
            self.send("ATPC")

    def test_abs_kept(self):
        self.initialize("01")
        for cmd in ("2193","2194","2195","2197"):
            self.assertIn("61 "+cmd[2:],self.send(cmd))
        self.assertIn("57 ",self.send("17FF00"))

    def test_climate_registers(self):
        self.initialize("29")
        for cmd in ("21C0","21C1","21C2","2182"):
            self.assertIn("61 "+cmd[2:],self.send(cmd))

    def test_unsupported_is_safe(self):
        self.initialize("29")
        self.assertIn("?",self.send("14FF00"))
        self.assertIn("?",self.send("308400"))
        self.assertIn("NO DATA",self.send("2193"))
        self.send("ATPC")
        self.assertIn("NO DATA",self.send("21C0"))

    def test_elm_options(self):
        self.assertIn("ELM327",self.send("ATI"))
        self.send("ATE0")
        self.assertNotIn("ATRV",self.send("ATRV"))
        self.assertRegex(self.send("ATRV"),r"14\.[0-4]V")
        self.send("ATS0")
        self.initialize("01")
        self.assertIn("6193",self.send("2193"))

    def test_history_not_truncated(self):
        self.assertEqual(len(self.data["ecus"]),7)
        for commands in self.data["ecus"].values():
            self.assertNotIn("2181",commands)
        self.initialize("29")
        self.assertIn("NO DATA",self.send("2181"))

    def test_multi_ecu_registers(self):
        for addr,commands in (
            ("29",("21C0","21C1","21C2","2182")),
            ("7A",("21A9","21AA","21AB","21AC","21AE","21AF")),
            ("01",("2193","2194","2197","2195","17FF00"))):
            self.initialize(addr)
            self.assertIn("61 80",self.send("2180"))
            for cmd in commands:
                self.assertIn("57 " if cmd=="17FF00" else "61 "+cmd[2:],self.send(cmd),addr+" "+cmd)
            self.send("ATPC")

    def test_one_shot_disconnect_survives_new_client(self):
        plan=FaultPlan(2)
        first=Elm(self.data,speed=0,fault_plan=plan)
        first.reply("ATI")
        first.reply("2180")
        with self.assertRaises(InjectedDisconnect):
            first.reply("2193")
        second=Elm(self.data,speed=0,fault_plan=plan)
        second.reply("ATSP5")
        second.reply("ATSH8101F1")
        self.assertIn(b"BUS INIT: OK",second.reply("ATFI"))
        self.assertIn(b"61 80",second.reply("2180"))
        self.assertIn(b"61 93",second.reply("2193"))

    def test_timed_replay_overlay(self):
        local={"schema":"local-timed-replay-v1","duration_ms":10000,"ecus":{"29":{"21C1":[{"raw":"61 C1 01","ms":0,"t_ms":2000},{"raw":"61 C1 02","ms":0,"t_ms":5000}]}}}
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"vehicle.local.json"
            p.write_text(json.dumps(local))
            data=load_dataset(p)
        elm=Elm(data,speed=0,started=100)
        self.elm=elm
        self.initialize("29")
        self.assertIn("61 80",self.send("2180"))
        with patch("elm_mock.time.monotonic",return_value=101):
            self.assertIn("NO DATA",self.send("21C1"))
        with patch("elm_mock.time.monotonic",return_value=106):
            self.assertIn("61 C1 02",self.send("21C1"))
        with patch("elm_mock.time.monotonic",return_value=113):
            self.assertIn("61 C1 01",self.send("21C1"))

    def test_stale_timed_measurement(self):
        data={"schema":"local-timed-replay-v1","duration_ms":100000,"ecus":{"29":{"21C1":[{"raw":"61 C1 01","ms":0,"t_ms":2000}]}}}
        self.elm=Elm(data,speed=0,started=100)
        self.initialize("29")
        with patch("elm_mock.time.monotonic",return_value=125):
            self.assertIn("61 C1 01",self.send("21C1"))
        with patch("elm_mock.time.monotonic",return_value=165):
            self.assertIn("NO DATA",self.send("21C1"))

    def test_traffic_trace(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"traffic.jsonl"
            trace=TrafficLog(p)
            chunks=iter([b"ATSP5\rATSH8129F1\rATFI\r",b"21C0\rATUNKNOWN\r14FF00\r\r",b""])
            replies=[]
            try:
                serve_stream(lambda:next(chunks),replies.append,self.elm,True,trace,"tcp")
            finally:
                trace.close()
            rows=[json.loads(line) for line in p.read_text().splitlines()]
            requests=[r for r in rows if r["event"]=="request"]
            responses=[r for r in rows if r["event"]=="response"]
            self.assertEqual(len(requests),7)
            self.assertEqual(requests[-1]["command"],"14FF00")
            self.assertEqual(requests[-1]["raw"],"")
            self.assertEqual(responses[3]["address"],"29")
            self.assertIn("?",responses[4]["raw"])
            self.assertIn("?",responses[5]["raw"])
            self.assertEqual(bytes.fromhex(responses[3]["wire_hex"]),replies[3])
            self.assertEqual(rows[-1]["event"],"session_end")

    def test_obd_emu_discovery(self):
        elm=Elm({"ecus":{}},speed=0,scenario=read_scenario("obd-emu"),started=100)
        with patch("obd_emu.time.monotonic",return_value=105):
            for cmd in ("AT","ATE0","ATL0","ATS0","ATH1","ATAL","ATSP0","ATAT2","ATST32"):
                self.assertIn(b"OK",elm.reply(cmd),cmd)
            self.assertIn(b"7E806410088188000",elm.reply("0100"))
            self.assertIn(b"7E804410C0D48",elm.reply("010C"))
            self.assertIn(b"7E803410D00",elm.reply("010D"))
            self.assertIn(b"A6",elm.reply("ATDPN"))
            self.assertIn(b"CAN 11/500",elm.reply("ATDP"))
            self.assertIn(b"OK",elm.reply("ATSP7"))
            self.assertIn(b"18DAF11006410088188000",elm.reply("0100"))
            self.assertIn(b"OK",elm.reply("ATH0"))
            self.assertIn(b"4300",elm.reply("03"))
            self.assertIn(b"4700",elm.reply("07"))
            self.assertIn(b"4A00",elm.reply("0A"))
            self.assertIn(b"NO DATA",elm.reply("04"))
            self.assertIn(b"NO DATA",elm.reply("22F190"))

    def test_scenario_names(self):
        names=list_scenarios()
        self.assertEqual(names,sorted(set(names)))
        self.assertTrue({"climate_ddt_0456","obd-emu","engine_communication_lost",
                         "engine_communication_recovery","engine_invalid_mapping",
                         "engine_unsupported_parameter","engine_low_battery_voltage"}.issubset(names))
        for name in names:self.assertEqual(read_scenario(name)["id"],name)
        with self.assertRaises(ValueError):
            read_scenario("../private")
        with self.assertRaises(ValueError):
            read_scenario("missing")

if __name__=="__main__":
    unittest.main()
