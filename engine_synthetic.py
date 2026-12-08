"""Synthetic EDC15C diagnostic scenarios, not a vehicle simulator or diagnosis.

Nominal magnitudes are rounded from aggregate candidate-decoded observations
(RPM ~900–1600, coolant ~20–82 C, rail ~250–450 bar, boost ~1000–1250 hPa,
MAF ~34–108 kg/h). Every response is newly generated, not an original frame.
Fault magnitudes and timing below are deliberately synthetic test stimuli.
"""
import math

CASES={"normal","injector_imbalance","pilot_zero_duration","pilot_unknown_status",
       "rail_deviation","egr_boost_deviation","synchronization_loss",
       "cold_start","warm_idle","static_rpm","road","electrical_load","warm_up",
       "cylinder_3_positive_correction","rail_undershoot","rail_overshoot","boost_deviation","egr_deviation"}

def encode_frame(command,case,elapsed):
    if case not in CASES:raise ValueError("Unknown synthetic diagnostic case")
    if command not in {"21A9","21AA","21AB","21AC","21B0","21B1","21B2","21B3","21B4"}:
        return None
    t=max(0,float(elapsed))
    rpm=900+int(8*math.sin(t/2))
    temp=82.0; speed=0.0; rail_target=300000; rail_actual=rail_target+int(3000*math.sin(t))
    boost_target=1030;boost_actual=boost_target+int(10*math.sin(t))
    maf=38.0; voltage=13.7;sync=4; pilot=380;pilot_status=0xFFFF
    air_target=500;air_actual=480; egr_target=1.3;egr_actual=1.32
    corrections=[-.4,-.3,1.0,-.3]
    if case=="injector_imbalance":corrections=[-2.0,-1.0,4.0,-1.0]
    elif case=="cylinder_3_positive_correction":corrections=[-.5,-.5,1.5,-.5]
    elif case=="rail_undershoot":rail_actual=rail_target-50000
    elif case=="rail_overshoot":rail_actual=rail_target+60000
    elif case=="boost_deviation":boost_actual=850
    elif case=="egr_deviation":egr_actual=2.2;air_actual=250
    elif case=="pilot_zero_duration":pilot=0
    elif case=="pilot_unknown_status":pilot_status=0x1234
    elif case=="rail_deviation":rail_actual=rail_target+60000*int(t%40<20)-50000*int(t%40>=20)
    elif case=="egr_boost_deviation":egr_actual=2.2;air_actual=250;boost_actual=850
    elif case=="synchronization_loss":sync=0 if t%30<10 else 4
    elif case=="cold_start":
        temp=20+min(20,t/10)
        rpm=0 if t<5 else 230 if t<8 else 950
        sync=0 if t<5 else 1 if t<8 else 4
        rail_actual=0 if t<5 else 180000 if t<8 else 300000
        pilot=0 if t<8 else 380
    elif case=="warm_idle":rpm=920+int(5*math.sin(t))
    elif case=="static_rpm":rpm=(900,1000,1500,2000,900)[min(4,int(t//20))]
    elif case=="road":
        phase=int(t//15)%4
        rpm=(900,1500,2000,1200)[phase];speed=(0,35,55,25)[phase]
        rail_target=(300000,350000,450000,250000)[phase];rail_actual=rail_target+2000
        boost_target=(1010,1100,1250,1020)[phase];boost_actual=boost_target-10
        maf=(35,65,105,45)[phase]
    elif case=="electrical_load":
        load=20<=t%60<40;voltage=13.1 if load else 13.7;rpm=940 if load else 900
    elif case=="warm_up":temp=min(82,20+t/5)
    b=bytearray(b"\xFF"*26);b[:2]=bytes.fromhex("61"+command[2:])
    def u(pos,value,step=1,offset=0):
        raw=round((value-offset)/step)
        b[pos-1:pos+1]=int(raw).to_bytes(2,"big",signed=raw<0)
    if command=="21AA":
        u(13,920);u(15,rpm);u(17,speed,.01);u(19,sync)
        # Pedal values deliberately omitted (candidate scaling ambiguity).
    elif command=="21A9":
        u(3,temp,.1,-273);u(5,6,.1,-273);u(7,32,.1,-273)
        u(9,1020);u(11,boost_actual);u(13,rail_actual,100);u(15,maf,.1)
        u(17,egr_actual,.0048);u(19,voltage,.0204);u(21,5,.01766);u(23,5,.01766)
    elif command=="21AB":
        u(7,rail_actual-rail_target,100);u(9,air_actual-air_target,.1)
        u(11,egr_actual-egr_target,.0048);u(13,boost_actual-boost_target)
    elif command=="21B0":
        u(13,boost_target);u(15,boost_actual);u(5,60,.02057)
    elif command=="21B1":
        u(3,0,.01);u(5,24,.023);u(7,pilot);u(9,pilot_status)
        u(11,0,.01);u(13,2,.023);u(15,680 if rpm else 0)
    elif command=="21B2":
        u(3,rail_target,100);u(5,rail_actual,100);u(7,sync)
    elif command=="21B3":
        u(3,air_target,.1);u(5,air_actual,.1);u(11,egr_actual,.0048)
        u(13,egr_target,.0048);u(17,egr_actual,.0048)
    elif command=="21B4":
        for pos,value in zip((19,21,23,25),corrections):u(pos,value,.01)
    elif command=="21AC":
        u(11,20,.01);u(13,30,.01);u(15,25,.01)
    return bytes(b).hex(" ").upper()
