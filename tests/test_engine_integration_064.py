import unittest
from elm_mock import Elm,read_scenario,list_scenarios,ENGINE_SCENARIOS
from engine_synthetic import encode_frame,CASES

REQUIRED=("healthy_idle","cold_start","warmup","injector_imbalance","cylinder_3_positive_correction",
 "pilot_injection_active","pilot_injection_disabled","rail_pressure_undershoot","rail_pressure_overshoot",
 "boost_deviation","egr_deviation","sync_lost","low_battery_voltage","communication_lost",
 "communication_recovery","invalid_mapping","unsupported_parameter","before_repair","after_repair")
def v(case,req,pos,signed=False,t=0):
    b=bytes.fromhex(encode_frame(req,case,t))
    return int.from_bytes(b[pos-1:pos+1],"big",signed=signed)
class IntegrationScenarios(unittest.TestCase):
    def test_inventory(self):
        for name in REQUIRED:
            id="engine_"+name
            self.assertIn(id,list_scenarios())
            config=read_scenario(id)
            self.assertEqual(config["id"],id)
            elm=Elm({"ecus":{"7A":{}}},0,scenario=config)
            for c in ("ATE0","ATSP5","ATSH817AF1","ATFI"):elm.reply(c)
            self.assertIn(b"61 80",elm.reply("2180"))
            if config["engine_case"] in CASES:self.assertIn(b"61 AA",elm.reply("21AA"))
    def test_distinct_stimuli(self):
        self.assertEqual(v("cylinder_3_positive_correction","21B4",23,True),150)
        for case,sign in (("rail_undershoot",-1),("rail_overshoot",1)):
            self.assertGreater(sign*(v(case,"21B2",5)-v(case,"21B2",3)),0)
        self.assertLess(v("boost_deviation","21B0",15),v("boost_deviation","21B0",13))
        self.assertGreater(v("egr_deviation","21B3",11),v("egr_deviation","21B3",13))
        self.assertGreater(v("normal","21B1",7),0)
        self.assertEqual(v("pilot_zero_duration","21B1",7),0)
        self.assertGreater(v("injector_imbalance","21B4",23,True),v("warm_idle","21B4",23,True))
