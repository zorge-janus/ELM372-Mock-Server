"""Synthetic generic OBD-II CAN profile, isolated from Renault KWP replay."""
import math
import re
import time

class ObdEmu:
    def __init__(self,started=None):
        self.started=time.monotonic() if started is None else started
        self.reset()
    def reset(self):
        self.selected=0
        self.detected=False
        self.headers=False
        self.header=None
        self.caf=True
    def reply(self,cmd):
        if cmd=="AT":return "OK"
        if cmd=="ATZ":
            self.reset()
            return None
        if cmd in ("ATH0","ATH1"):
            self.headers=cmd=="ATH1"
            return "OK"
        if re.fullmatch(r"ATSP[067]",cmd):
            self.selected=int(cmd[-1]);self.detected=False;self.header=None
            return "OK"
        if cmd=="ATPC":
            self.detected=False
            return "OK"
        if cmd=="ATDPN":return ("A6" if self.detected else "0") if self.selected==0 else str(self.selected)
        if cmd=="ATDP":
            if self.selected==0 and not self.detected:return "AUTO"
            return ("AUTO, " if self.selected==0 else "")+"ISO 15765-4 (CAN "+("29" if self.selected==7 else "11")+"/500)"
        if re.fullmatch(r"ATSH(?:[0-9A-F]{3}|[0-9A-F]{8})",cmd):
            self.header=cmd[4:]
            return "OK"
        if cmd in ("ATCAF0","ATCAF1"):
            self.caf=cmd=="ATCAF1";return "OK"
        if cmd in ("ATAL","ATAT0","ATAT1","ATAT2","ATCFC0","ATCFC1") or re.fullmatch(r"ATST[0-9A-F]{2}",cmd):return "OK"
        if not re.fullmatch(r"[0-9A-F]+",cmd) or len(cmd)%2:return None
        if not self.caf:return "NO DATA"
        if self.header not in (None,"7DF","7E0","18DB33F1","18DA10F1"):return "NO DATA"
        phase=(time.monotonic()-self.started)%120
        rpm=850 if phase<20 or phase>=100 else round(1700+350*math.sin(phase/8))
        speed=0 if phase<20 or phase>=100 else round(45+15*math.sin(phase/12))
        # PID bitmap advertises only the supported 01,05,0C,0D,11.
        bitmap=sum(1<<(32-p) for p in (1,5,12,13,17))
        payloads={"0100":bytes([0x41,0])+bitmap.to_bytes(4,"big"),
                  "0101":bytes.fromhex("410100000000"),
                  "0105":bytes([0x41,5,min(130,60+int(phase/2))]),
                  "010C":bytes([0x41,12])+(rpm*4).to_bytes(2,"big"),
                  "010D":bytes([0x41,13,speed]),
                  "0111":bytes([0x41,17,30 if speed==0 else 65]),
                  "03":bytes.fromhex("4300"),"07":bytes.fromhex("4700"),"0A":bytes.fromhex("4A00")}
        if cmd not in payloads:return "NO DATA"
        self.detected=True
        payload=payloads[cmd]
        if self.headers:
            header="18 DA F1 10" if self.selected==7 else "7E8"
            return header+" "+bytes([len(payload)]).hex(" ").upper()+" "+payload.hex(" ").upper()
        return payload.hex(" ").upper()
