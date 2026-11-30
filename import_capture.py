"""Build a LOCAL time-indexed replay from DDT Mobile capture events.
Never commit the generated file or source vehicle log to a public repository.
"""
import argparse
import collections
import json
import re
from pathlib import Path

ALLOWED={
    "01":{"2193","2194","2195","2197","17FF00"},
    "29":{"21C0","21C1","21C2","2182"},
    "7A":{"21A9","21AA","21AB","21AC","21AE","21AF"},
}
def build(path):
    rows=[]
    with Path(path).open(encoding="utf-8-sig",errors="replace") as stream:
        for line in stream:
            if " CAPTURE {" not in line:
                continue
            try:
                x=json.loads(line.split(" CAPTURE ",1)[1])
                a=x.get("address"); r=x.get("request"); raw=x.get("raw","")
                if x.get("event")!="sample" or r not in ALLOWED.get(a,()) or x.get("state")!="positive":
                    continue
                compact="".join(raw.split()).upper()
                prefix="57" if r=="17FF00" else "61"+r[2:]
                if not re.fullmatch(r"(?:[0-9A-F]{2})+",compact) or not compact.startswith(prefix):
                    continue
                stamp=int(x["epoch_ms"])
                if stamp<=0: continue
                rows.append((stamp,a,r," ".join(compact[i:i+2] for i in range(0,len(compact),2)),max(0,min(10000,int(x.get("elapsed_ms",0))))))
            except (ValueError,TypeError,KeyError,AttributeError):
                continue
    if not rows: raise ValueError("No verified supported samples")
    rows.sort()
    origin=rows[0][0]
    ecus=collections.defaultdict(lambda:collections.defaultdict(list))
    for stamp,a,r,raw,ms in rows:
        ecus[a][r].append({"raw":raw,"ms":ms,"t_ms":stamp-origin})
    return {"schema":"local-timed-replay-v1","duration_ms":rows[-1][0]-origin+1,"ecus":ecus}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log",type=Path)
    parser.add_argument("--out",type=Path,default=Path("vehicle.local.json"))
    args=parser.parse_args()
    data=build(args.log)
    with args.out.open("x",encoding="utf-8") as out:
        json.dump(data,out,separators=(",",":"))
    print("Local replay saved:",args.out)
    print("Verified samples:",sum(len(v) for ecu in data["ecus"].values() for v in ecu.values()))
if __name__=="__main__":main()
