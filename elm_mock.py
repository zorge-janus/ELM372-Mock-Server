"""Offline ELM327 KWP simulator with scenario files; no vehicle I/O."""
import argparse
import bisect
import collections
import json
from pathlib import Path
import re
import socketserver
import time
import threading
import datetime
import uuid

from dataset import load_dataset
from obd_emu import ObdEmu
from dynamic import dropout, encode
from engine_synthetic import CASES, encode_frame
from espace_synthetic import Espace, SCENARIOS as ESPACE_SCENARIOS

ROOT = Path(__file__).resolve().parent
SCENARIOS = ROOT / "scenarios"

# Canonical task scenario IDs reuse existing generators; no duplicate implementation.
ENGINE_SCENARIOS={
    "engine_healthy_idle":"warm_idle","engine_cold_start":"cold_start","engine_warmup":"warm_up",
    "engine_injector_imbalance":"injector_imbalance","engine_cylinder_3_positive_correction":"cylinder_3_positive_correction",
    "engine_pilot_injection_active":"normal","engine_pilot_injection_disabled":"pilot_zero_duration",
    "engine_rail_pressure_undershoot":"rail_undershoot","engine_rail_pressure_overshoot":"rail_overshoot",
    "engine_boost_deviation":"boost_deviation","engine_egr_deviation":"egr_deviation","engine_sync_lost":"synchronization_loss",
    "engine_low_battery_voltage":"low_battery_voltage","engine_communication_lost":"communication_lost",
    "engine_communication_recovery":"communication_recovery","engine_invalid_mapping":"invalid_mapping",
    "engine_unsupported_parameter":"unsupported_parameter","engine_before_repair":"injector_imbalance",
    "engine_after_repair":"warm_idle",
}
for _case in CASES:
    ENGINE_SCENARIOS.setdefault("engine_"+_case,_case)

def list_scenarios():
    return sorted({p.stem for p in SCENARIOS.glob("*.json")}|set(ENGINE_SCENARIOS)|set(ESPACE_SCENARIOS))

def read_scenario(name):
    if not re.fullmatch(r"[a-z][a-z0-9_-]*",name):
        raise ValueError("Scenario must be a simple name from scenarios/")
    if name in ESPACE_SCENARIOS:
        return dict(id=name,mode="synthetic_espace",espace_case=ESPACE_SCENARIOS[name],description="Synthetic seven ECU mixed KWP/CAN transport stimulus")
    if name in ENGINE_SCENARIOS:
        return dict(id=name,mode="synthetic_engine",engine_case=ENGINE_SCENARIOS[name],clock_rate=1,cycle_seconds=360,description="Synthetic test stimulus, not a confirmed diagnosis")
    path=SCENARIOS / (name+".json")
    if not path.is_file():
        raise ValueError("Unknown scenario "+name+"; available: "+", ".join(list_scenarios()))
    config=json.loads(path.read_text(encoding="utf-8"))
    if config.get("id") != name or config.get("mode") not in ("replay","dynamic_climate","obd_emu","synthetic_engine"):
        raise ValueError("Invalid scenario metadata: "+path.name)
    if not 0<float(config.get("clock_rate",1))<=100 or float(config.get("cycle_seconds",240))<=0:
        raise ValueError("Invalid scenario clock")
    if config["mode"]=="synthetic_engine" and config.get("engine_case") not in CASES | {"communication_lost","communication_recovery","invalid_mapping","unsupported_parameter","low_battery_voltage"}:
        raise ValueError("Invalid engine scenario")
    return config

class InjectedDisconnect(ConnectionError):
    """Synthetic transport interruption, not an ECU fault."""

class FaultPlan:
    def __init__(self, after=0):
        self.after=after
        self.count=0
        self.fired=False
        self.lock=threading.Lock()
    def check(self, command):
        if not self.after or not re.fullmatch(r"(?:21[0-9A-F]{2}|22[0-9A-F]{4}|1A[0-9A-F]{2}|17FF00)",command):
            return
        with self.lock:
            self.count+=1
            if self.count>=self.after and not self.fired:
                self.fired=True
                raise InjectedDisconnect("one-shot diagnostic transport interruption")

class TrafficLog:
    """Local JSONL trace; exclusive file creation, flush each event."""
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.file=self.path.open("x",encoding="utf-8")
        self.lock=threading.Lock()
        self.start=time.monotonic()
        self.seq=0
    def event(self,session,kind,**fields):
        with self.lock:
            self.seq+=1
            row=dict(seq=self.seq,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                     elapsed_ms=round((time.monotonic()-self.start)*1000),session=session,event=kind,**fields)
            self.file.write(json.dumps(row,ensure_ascii=True)+"\n")
            self.file.flush()
    def close(self):
        with self.lock:self.file.close()

class Elm:
    def __init__(self, dataset, speed=.1, definition=None, scenario=None, fault_plan=None, started=None):
        self.ecus=dataset["ecus"]
        self.duration_ms=dataset.get("duration_ms",0)
        self.timed=dataset.get("schema")=="local-timed-replay-v1"
        self.times={(a,r):[row["t_ms"] for row in rows] for a,commands in self.ecus.items() for r,rows in commands.items() if rows and "t_ms" in rows[0]}
        self.speed=speed
        self.definition=definition
        self.scenario=scenario or read_scenario("climate_ddt_0456")
        if self.scenario["mode"]=="synthetic_engine" and "7A" not in self.ecus:self.ecus=dict(self.ecus,**{"7A":{}})
        self.indices=collections.Counter()
        self.climate_started=False
        self.started=time.monotonic() if started is None else started
        self.fault_plan=fault_plan
        self.obd=ObdEmu(self.started) if self.scenario["mode"]=="obd_emu" else None
        self.espace=Espace(self.scenario["espace_case"]) if self.scenario["mode"]=="synthetic_espace" else None
        self.engine_inits=0
        self.reset()
    def reset(self):
        self.address=None
        self.initialized=False
        self.echo=True
        self.spaces=True
        self.lf=False
        self.last=None
        self.protocol=False
        self.climate_started=False
    def reply(self,line):
        command=re.sub(r"\s+","",line).upper()
        if not command:
            if self.last is None:
                return b">"
            command=self.last
        if self.fault_plan is not None:
            self.fault_plan.check(command)
        echo=self.echo
        self.last=command
        delay=20
        obd_response=self.obd.reply(command) if self.obd is not None else None
        if self.espace is not None:
            if (self.espace.case=="route_1a_disconnect" and command=="2180"
                    and self.espace.protocol=="ATSP8" and self.espace.tx=="711" and self.espace.rx=="731"):
                raise InjectedDisconnect("synthetic 1A CAN250 transport loss")
            out=self.espace.reply(command)
            self.address=self.espace.address;self.initialized=self.espace.initialized or self.espace.opened
            if command=="ATZ":self.echo=True;self.spaces=True;self.lf=False
            elif command in ("ATE0","ATE1"):self.echo=command.endswith("1")
            elif command in ("ATS0","ATS1"):self.spaces=command.endswith("1")
            elif command in ("ATL0","ATL1"):self.lf=command.endswith("1")
        elif obd_response is not None:
            out=obd_response
        elif command=="ATZ":
            self.reset()
            out="ELM327 v1.5"
            delay=825
        elif command=="ATI":
            out="ELM327 v1.5"
        elif command=="ATRV":
            out="11.0V" if self.scenario.get("engine_case")=="low_battery_voltage" else f"{14.2+0.12*__import__('math').sin((time.monotonic()-self.started)/9):.1f}V"
        elif command=="ATE0":
            self.echo=False
            out="OK"
        elif command=="ATE1":
            self.echo=True
            out="OK"
        elif command in ("ATL0","ATL1"):
            self.lf=command.endswith("1")
            out="OK"
        elif command in ("ATS0","ATS1"):
            self.spaces=command.endswith("1")
            out="OK"
        elif command in ("ATH0","ATAT0","ATSTFF"):
            out="OK"
        elif command=="ATSP5":
            self.protocol=True
            self.initialized=False
            out="OK"
        elif command=="ATPC":
            self.initialized=False
            self.climate_started=False
            out="OK"
        elif re.fullmatch(r"ATSH81[0-9A-F]{2}F1",command):
            self.address=command[6:8]
            self.initialized=False
            out="OK"
        elif command=="ATFI":
            self.initialized=self.protocol and self.address in self.ecus
            if self.initialized and self.address=="7A":self.engine_inits+=1
            out="BUS INIT: OK" if self.initialized else "BUS INIT: ERROR"
            delay=430
        elif command=="ATDP":
            out="ISO 14230-4 (KWP FAST)" if self.protocol else "AUTO"
        elif command=="ATDPN":
            out="5" if self.protocol else "0"
        elif command.startswith("AT"):
            out="?"
        elif not re.fullmatch(r"(?:21[0-9A-F]{2}|22[0-9A-F]{4}|1A[0-9A-F]{2}|17FF00)",command):
            out="?"
        elif command in ("2181","22F190","1A90","1A80"):
            out="NO DATA"
        elif not self.initialized:
            out="NO DATA"
            delay=1200
        elif self.address=="7A" and self.scenario["mode"]=="synthetic_engine":
            case=self.scenario["engine_case"]
            # Synthetic data, not a model of measured engine behaviour.
            if command=="2180":
                identity="618082006119911D303337200000000000CBC100"
                if case=="invalid_mapping":identity=identity[:14]+"23"+identity[16:]
                out=bytes.fromhex(identity).hex(" ").upper()
            elif case=="communication_lost" or (case=="communication_recovery" and self.engine_inits<2):
                out="NO DATA"
            elif case=="unsupported_parameter" and command=="21B1":
                out="7F 21 31"
            elif case in CASES and command.startswith("21"):
                elapsed=(time.monotonic()-self.started)*float(self.scenario.get("clock_rate",1))
                out=encode_frame(command,case,elapsed) or "NO DATA"
            elif command in ("21AA","21A9","21AB","21AC","21AE","21B0","21B1","21B2","21B3","21B4"):
                out=bytes.fromhex("61"+command[2:]+"00"*24).hex(" ").upper()
            elif command=="21AF":
                out=bytes.fromhex("61AF"+"00"*18).hex(" ").upper()
            elif command=="17FF00":
                out="57 00"
            else:
                out="NO DATA"
            if not self.spaces and re.fullmatch(r"(?:[0-9A-Fa-f]{2}\s*)+",out):
                out="".join(out.split())
        else:
            samples=self.ecus.get(self.address,{}).get(command,[])
            if samples:
                key=(self.address,command)
                if key in self.times:
                    phase=int((time.monotonic()-self.started)*1000)%self.duration_ms
                    i=bisect.bisect_right(self.times[key],phase)-1
                    entry=samples[max(0,i)]
                    if i<0 or (command!="17FF00" and phase-entry["t_ms"]>60000):
                        entry={"raw":"NO DATA","ms":20}
                else:
                    i=self.indices[key]
                    self.indices[key]+=1
                    entry=samples[i%len(samples)]
                out=entry["raw"]
                delay=entry["ms"]
            else:
                out="NO DATA"
                delay=1200
            if (not self.timed and samples and self.definition is not None
                    and self.scenario["mode"]=="dynamic_climate"
                    and self.address=="29" and command in ("21C0","21C1","21C2","2182")):
                elapsed=time.monotonic()-self.started
                if dropout(command,elapsed,self.scenario):
                    out="NO DATA"
                else:
                    # Use first recorded frame as a stable baseline for all dynamic fields.
                    out=encode(self.definition,command,entry["raw"],elapsed,self.scenario)
            if not self.timed and samples and self.address=="01" and command=="17FF00":
                phase=(time.monotonic()-self.started)%240
                if phase<180 or phase>=220:
                    out="57 00"
            if not self.spaces and re.fullmatch(r"(?:[0-9A-Fa-f]{2}\s*)+",out):
                out="".join(out.split())
        if self.obd is not None and not self.spaces and obd_response is not None:
            if re.fullmatch(r"[0-9A-F ]+",out):out=out.replace(" ","")
        if self.speed:
            time.sleep(delay*self.speed/1000)
        separator="\r\n" if self.lf else "\r"
        print(f"{self.address or '--'} {command} -> {out}",flush=True)
        return ((command+separator if echo else "")+out+separator+">").encode("ascii",errors="replace")

def serve_stream(read,write,elm,stop_on_empty=False,trace=None,transport="unknown"):
    pending=bytearray()
    session=uuid.uuid4().hex[:12]
    overflow=False
    def log(kind,**fields):
        if trace is not None:trace.event(session,kind,**fields)
    log("session_start",transport=transport)
    try:
        while True:
            data=read()
            if not data:
                if stop_on_empty:return
                continue
            for char in data:
                if char==13:
                    wire=bytes(pending)
                    pending.clear()
                    if overflow:
                        overflow=False
                        log("framing_error",reason="command exceeds 1024 bytes")
                        write(b"?\r>")
                        continue
                    line=wire.decode("ascii",errors="replace")
                    normalized=re.sub(r"\s+","",line).upper()
                    effective=normalized or elm.last
                    before=elm.address
                    started=time.monotonic()
                    log("request",raw=line,wire_hex=(wire+b"\r").hex(),command=effective,
                        address=before,initialized=elm.initialized)
                    try:
                        response=elm.reply(line)
                        write(response)
                    except Exception as exc:
                        log("exchange_error",command=effective,address=elm.address,error=type(exc).__name__,detail=str(exc))
                        raise
                    log("response",command=effective,address=elm.address,address_before=before,
                        initialized=elm.initialized,raw=response.decode("ascii",errors="replace"),
                        wire_hex=response.hex(),duration_ms=round((time.monotonic()-started)*1000))
                elif char==10:
                    continue
                elif not overflow:
                    if len(pending)<1024:pending.append(char)
                    else:pending.clear();overflow=True
    finally:
        if pending:log("partial_request",wire_hex=bytes(pending).hex())
        log("session_end")


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list-scenarios",action="store_true",help="Show scenario names and exit")
    parser.add_argument("--scenario",default="climate_ddt_0456",help="Name of scenarios/<name>.json")
    parser.add_argument("--definition",type=Path,help="Local original Clim_J81_Serie_(vers07).json for dynamic CLIMAT")
    parser.add_argument("--data",type=Path,help="Optional external vehicle.json; default bundled sanitized replay corpus")
    parser.add_argument("--serial",help="Incoming Bluetooth SPP COM port, for example COM9")
    parser.add_argument("--host",default="127.0.0.1")
    parser.add_argument("--port",type=int,default=35000)
    parser.add_argument("--speed",type=float,default=.1)
    parser.add_argument("--disconnect-after",type=int,default=0,help="TCP only: close one client connection after N diagnostic requests, once per server run")
    parser.add_argument("--traffic-log",type=Path,help="Local JSONL request/response trace; must be a new file")
    parser.add_argument("--no-traffic-log",action="store_true",help="Disable default local traffic recording")
    args=parser.parse_args(argv)
    if args.traffic_log and args.no_traffic_log:parser.error("Choose one logging option")
    if args.disconnect_after<0 or (args.serial and args.disconnect_after):
        parser.error("--disconnect-after requires TCP and a nonnegative count")
    if args.list_scenarios:
        for name in list_scenarios():
            item=read_scenario(name)
            print(f"{name:25} {item.get('description','')}")
        return
    try:
        scenario=read_scenario(args.scenario)
    except ValueError as exc:
        parser.error(str(exc))
    if not 0<=args.speed<=2:
        parser.error("--speed must be 0..2")
    dataset={"ecus":{}} if scenario["mode"] in ("obd_emu","synthetic_espace") else load_dataset(args.data)
    definition=None
    if scenario.get("required_fields") and dataset.get("schema")=="local-timed-replay-v1":
        parser.error("Selected fault scenario requires dynamic frames, not timed replay")
    if dataset.get("schema")!="local-timed-replay-v1" and scenario["mode"]=="dynamic_climate":
        path=args.definition or (ROOT/"Clim_J81_Serie_(vers07).json")
        if not path.is_file():
            parser.error("Scenario requires original Clim_J81_Serie_(vers07).json in project folder or --definition PATH")
        if path.name!="Clim_J81_Serie_(vers07).json":
            parser.error("Expected original Clim_J81_Serie_(vers07).json")
        definition=json.loads(path.read_text(encoding="utf-8-sig"))
        commands={r.get("sentbytes") for r in definition.get("requests",[])}
        if not {"21C0","21C1","21C2","2182"}.issubset(commands):
            parser.error("DDT definition missing required CLIMAT registers")
        for command,names in scenario.get("required_fields",{}).items():
            matches=[r for r in definition.get("requests",[]) if r.get("sentbytes")==command]
            if len(matches)!=1 or any(n not in matches[0].get("receivebyte_dataitems",{}) or n not in definition.get("data",{}) for n in names):
                parser.error("Fault scenario fields missing or ambiguous: "+command)
            if not dataset.get("ecus",{}).get("29",{}).get(command):
                parser.error("Fault scenario missing seed frames: "+command)
    fault_plan=FaultPlan(args.disconnect_after)
    vehicle_started=time.monotonic()
    print("OFFLINE MOCK / no vehicle connection",flush=True)
    print("Scenario:",scenario["id"],"mode:",scenario["mode"],"clock rate:",scenario.get("clock_rate",1),flush=True)
    trace=None
    if not args.no_traffic_log:
        path=args.traffic_log or ROOT/"logs"/("traffic_"+datetime.datetime.now().strftime("%Y%m%d_%H%M%S")+"_"+uuid.uuid4().hex[:6]+".jsonl")
        trace=TrafficLog(path)
        print("Traffic log:",trace.path,flush=True)
    if args.serial:
        try:
            import serial
        except ImportError:
            parser.error("Install pyserial: py -3 -m pip install pyserial")
        with serial.Serial(args.serial,38400,timeout=.2,write_timeout=5) as port:
            print("Bluetooth SPP:",args.serial,flush=True)
            elm=Elm(dataset,args.speed,definition,scenario,started=vehicle_started)
            serve_stream(lambda:port.read(port.in_waiting or 1),port.write,elm,trace=trace,transport="serial")
    else:
        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                print("TCP client:",self.client_address,flush=True)
                elm=Elm(dataset,args.speed,definition,scenario,fault_plan,vehicle_started)
                try:
                    serve_stream(lambda:self.request.recv(4096),self.request.sendall,elm,True,trace=trace,transport="tcp")
                except (ConnectionError,OSError) as exc:
                    print("TCP disconnected:",exc,flush=True)
        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address=True
            daemon_threads=True
        with Server((args.host,args.port),Handler) as server:
            print("TCP server:",server.server_address,flush=True)
            server.serve_forever()

if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped")
