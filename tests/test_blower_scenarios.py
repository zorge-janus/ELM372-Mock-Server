import unittest
from dynamic import encode, values
from elm_mock import read_scenario

class BlowerScenarios(unittest.TestCase):
    def test_channel_swap(self):
        for failed in (1,2):
            s=read_scenario(f"hvac_blower_{failed}_no_load")
            d={"endian":"Big","requests":[],"data":{},"devices":[]}
            flags={}
            speeds={}
            for ch,offset in ((1,3),(2,2)):
                for name,byte in ((f"Panne prés. retour{ch} vitesse pulseur",7),(f"panne mémo retour{ch} vitesse pulseur",19)):
                    flags[name]={"firstbyte":byte,"bitoffset":offset}
                    d["data"][name]={"bitscount":1,"lists":{"0":"OK","1":"Défaut"}}
                name="Mesure vitesse GMV Pulseur1" if ch==1 else "Mesure vitesse GMV pulseur2"
                speeds[name]={"firstbyte":8 if ch==1 else 28}
                d["data"][name]={"scaled":True,"step":0.390625}
            speeds["Consigne PWM GMV habitacle"]={"firstbyte":19}
            d["data"]["Consigne PWM GMV habitacle"]={"scaled":True,"step":0.390625}
            d["devices"]=[{"devicedata":{n:"1" for n in flags}}]
            d["requests"]=[{"sentbytes":"21C0","receivebyte_dataitems":flags},{"sentbytes":"21C1","receivebyte_dataitems":speeds}]
            for t in (0,100,239,240):
                a=bytes.fromhex(encode(d,"21C0","61 C0"+" FF"*24,t,s))
                b=bytes.fromhex(encode(d,"21C1","61 C1"+" 00"*29,t,s))
                mask=16 if failed==1 else 32
                self.assertEqual(a[6]&48,mask)
                self.assertEqual(a[18]&48,mask)
                self.assertEqual(b[7],0 if failed==1 else 128)
                self.assertEqual(b[27],0 if failed==2 else 128)
                self.assertEqual(b[18],128)
