"""Synthetic mixed KWP/CAN reference-profile stimulus for Espace dashboards.
No vehicle connection, no captured frames, no VIN or proprietary XML.
Identity part numbers are fabricated. Payloads test transport/length only;
zeros and illustrative bytes do not represent validated physical values.
"""
import re

SCENARIOS={
    "espace_065_seven_ecus":"normal",
    "espace_065_cluster_noise":"noise",
    "espace_065_cluster_absent":"absent",
    "espace_065_cluster_short":"short",
    "espace_065_cluster_negative":"negative",
    "espace_067_limited_adapter":"limited_adapter",
    "espace_067_can500_error":"can500_error",
    "espace_067_route_1a_noise":"route_1a_noise",
    "espace_067_route_1a_disconnect":"route_1a_disconnect",
    "espace_067_service_preview":"service_preview",
    "espace_067_service_reset_ok":"service_reset_ok",
    "espace_067_service_reset_rejected":"service_reset_rejected",
    "espace_067_service_reset_lost_ack":"service_reset_lost_ack",
    "espace_067_service_reset_mismatch":"service_reset_mismatch",
    "espace_067_service_reset_absent":"service_reset_absent",
    "espace_067_service_reset_wrong_identity":"service_reset_wrong_identity",

}
# Synthetic identity shape compatible with the scanner's 2180 decoder.
# Match declared reference definition families, NOT actual car identities.
PROFILE={
    "01":(17,"368","52AD","0014"),
    "0D":(8,"AFJ","D100","3000"),
    "26":(21,"021","0041","00C6"),
    "29":(17,"189","0011","0016"),
    "2C":(45,"219","0102","0101"),
    "51":(16,"DX2","0051","B401"),
    "7A":(35,"037","00CB","C100"),
}
LENGTHS={
    "01":{"2193":12,"2194":4,"2195":8,"2197":9,"2198":12},
    "0D":{"2190":15,"2191":25,"2197":16},
    "26":{"21DA":24,"21DE":13,"2196":29},
    "29":{"21C0":26,"21C1":31},
    "2C":{"2185":24,"2189":16},
    "51":{"2110":19,"2111":46,"2112":47,"2118":5,"2119":4,"211A":3},
    "7A":{c:26 for c in ("21A9","21AA","21AB","21B1","21B2","21B3","21B4")},
}

def identity(address):
    diag,supplier,soft,version=PROFILE[address]
    return (b"\x61\x80"+bytes.fromhex("99000000"+address)+bytes([diag])
            +supplier.encode("ascii").ljust(4,b" ")+b"\x00"*4+bytes.fromhex(soft+version))

def frames(payload,rx="763"):
    def line(data):return rx+" "+data.hex(" ").upper()
    if len(payload)<=7:return line(bytes([len(payload)])+payload)
    out=[line(bytes([0x10|(len(payload)>>8),len(payload)&255])+payload[:6])]
    for seq,start in enumerate(range(6,len(payload),7),1):
        out.append(line(bytes([0x20|(seq&15)])+payload[start:start+7]))
    return "\r".join(out)

class Espace:
    """Small explicit adapter state machine; not a general CAN emulator."""
    def __init__(self,case):
        self.case=case
        # Volatile, fabricated counters. ATZ/ATPC do not reset these values.
        # A newly constructed emulator is a new fixture, not durable storage.
        self.service_km=0;self.service_months=6
        self.service_writes=[]
        self.reset()
    def reset(self):
        self.protocol=None;self.address=None;self.tx=None;self.rx=None
        self.initialized=False;self.opened=False;self.headers=False
    def reply(self,c):
        if c=="ATZ":self.reset();return "ELM327 synthetic"
        if c=="ATI":return "ELM327 synthetic"
        if c=="ATRV":return "12.2V" if self.case=="limited_adapter" else "13.8V"
        if c in ("ATE0","ATE1","ATL0","ATL1","ATS0","ATS1","ATAT0","ATSTFF","ATD0","ATCAF1","ATCFC1","ATAL","ATFCSD300000","ATFCSM1"):return "OK"
        if c in ("ATH0","ATH1"):self.headers=c=="ATH1";return "OK"
        if c=="ATPC":self.initialized=False;self.opened=False;self.tx=None;self.rx=None;self.address=None;return "OK"
        if c in ("ATSP5","ATSP6","ATSP8"):
            self.protocol=c;self.initialized=False;self.opened=False;self.tx=None;self.rx=None;self.address=None;return "OK"
        if c=="ATDP":return {"ATSP5":"ISO 14230-4 (KWP FAST)","ATSP8":"ISO 15765-4 (CAN 11/250)","ATSP6":"ISO 15765-4 (CAN 11/500)"}.get(self.protocol,"AUTO")
        if c=="ATDPN":return self.protocol[-1] if self.protocol else "0"
        if re.fullmatch(r"ATSH81[0-9A-F]{2}F1",c):
            self.address=c[6:8];self.initialized=False;return "OK"
        if re.fullmatch(r"ATSH[0-9A-F]{3}",c):
            self.tx=c[4:];self.address="51" if self.tx=="743" else None;self.opened=False;return "OK"
        if re.fullmatch(r"ATCRA[0-9A-F]{3}",c):self.rx=c[5:];return "OK"
        if re.fullmatch(r"ATFCSH[0-9A-F]{3}",c):return "OK"
        if c=="ATFI":
            if self.case=="limited_adapter":return "?"
            self.initialized=self.protocol=="ATSP5" and self.address in PROFILE and self.address!="51"
            return "BUS INIT: OK" if self.initialized else "BUS INIT: ERROR"
        if c.startswith("AT"):return "?"
        can=self.protocol=="ATSP8" and self.tx=="743" and self.rx=="763" and self.headers
        kwp=self.protocol=="ATSP5" and self.initialized
        if c=="2180" and self.protocol=="ATSP6" and self.case=="can500_error":return "CAN ERROR"
        if c=="2180" and self.protocol=="ATSP8" and self.tx=="711" and self.rx=="731" and self.case=="route_1a_noise":
            # Bounded synthetic malformed continuation frames, not captured traffic.
            return "\r".join("731 28 00 01 02 03 04 05 06" for _ in range(32))
        if can and self.case=="limited_adapter":return "UNABLE TO CONNECT"
        if not (can or kwp):return "NO DATA"
        if can and self.case=="absent":return "NO DATA"
        if c=="10C0" and can:self.opened=True;return frames(b"\x50\xc0")
        if can and not self.opened:return frames(b"\x7f\x21\x22") if c=="2180" else "NO DATA"
        reset_case=self.case.startswith("service_reset_")
        if can and reset_case and re.fullmatch(r"3B(?:19[0-9A-F]{4}|1A[0-9A-F]{2})",c):
            # ONLY this synthetic fixture accepts the two current-counter
            # writes, only the configured fixture target, never configuration.
            if self.case in ("service_reset_absent","service_reset_wrong_identity"):
                return frames(bytes.fromhex("7F3B31"))
            if c not in ("3B192710","3B1A0C"):
                return frames(bytes.fromhex("7F3B31"))
            self.service_writes.append(c)
            if c=="3B192710":
                if self.case=="service_reset_mismatch":self.service_km=9999
                else:self.service_km=10000
                if self.case=="service_reset_lost_ack":return "NO DATA"
                return frames(bytes.fromhex("7B19"))
            if self.case=="service_reset_rejected":
                return frames(bytes.fromhex("7F3B22"))
            self.service_months=12
            return frames(bytes.fromhex("7B1A"))
        if c=="2180":
            payload=identity(self.address)
            if can and self.case=="service_reset_wrong_identity":
                payload=payload[:-2]+bytes.fromhex("FFFF")
        elif c=="17FF00":payload=b"\x57\x00"
        elif c in LENGTHS.get(self.address,{}):
            payload=bytes.fromhex("61"+c[2:])+bytes(LENGTHS[self.address][c]-2)
            if can and (self.case=="service_preview" or reset_case):
                b=bytearray(payload)
                if c=="2111":b[18:20]=bytes([254 if self.case=="service_reset_absent" else 10,12])
                if c=="2118":b[2:5]=(123456).to_bytes(3,"big")
                if c=="2119":b[2:4]=self.service_km.to_bytes(2,"big")
                if c=="211A":b[2]=self.service_months
                if c=="2112":b[19:21]=(2100).to_bytes(2,"big");b[23:25]=(2200).to_bytes(2,"big")
                payload=bytes(b)
            if can and c=="2112":
                if self.case=="short":payload=payload[:4]
                if self.case=="negative":payload=b"\x7f\x21\x31"
        elif re.fullmatch(r"(?:21[0-9A-F]{2}|22[0-9A-F]{4})",c):return "NO DATA"
        else:return "?"
        if not can:return payload.hex(" ").upper()
        out=frames(payload)
        if self.case=="noise":out="731 03 61 12 55\r"+out
        return out
