"""Observed mapper bank sharing across title, menus, gameplay, results and screen groups."""
from common import *
import csv,re,collections
ROM=SOURCE.read_bytes();C=ROM[131088:]
tags=["phase0","team_scan","affiliations_slow","vs_state","p3_team_probe","p3_state_probe","american_final_probe","world_final_probe","victory_probe","p2_vs_names"]+[f"p2_stage_{i}" for i in range(13)]
usage=collections.defaultdict(set);proof=0
for tag in tags:
 log=ROOT/f"workspace/traces/{tag}_smoke.txt";trace=ROOT/f"workspace/traces/{tag}_ppu.csv"
 if not log.exists() or not trace.exists():continue
 frames={int(f):n for n,f in re.findall(r"(?m)^([A-Za-z0-9_]+) frame=(\d+)$",log.read_text())}
 r={};sel=0;ctrl=0;snap={}
 with trace.open(newline="") as f:
  for a in csv.DictReader(f):
   fr=int(a["frame"]);v=int(a["value"],16)
   if a["reg"]=="8000":sel=v
   elif a["reg"]=="8001":r[sel&7]=v
   elif a["reg"]=="2000":ctrl=v
   if fr in frames:snap[fr]=(sel,r.copy(),ctrl)
 for f,n in frames.items():
  vpath=ROOT/f"workspace/traces/{tag}_{n}_vram.bin"
  if f not in snap or not vpath.exists():continue
  sel,r,ctrl=snap[f]
  if not all(k in r for k in range(6)):continue
  a=[r[0]&254,(r[0]&254)+1,r[1]&254,(r[1]&254)+1]
  b=[r[k] for k in range(2,6)];bs=b+a if sel&128 else a+b
  v=vpath.read_bytes()
  for slot,bank in enumerate(bs):
   if bank<128 and v[slot*1024:(slot+1)*1024]==C[bank*1024:(bank+1)*1024]:
    role="BG" if bool(slot>=4)==bool(ctrl&16) else "SPR/CHR"
    usage[bank].add(f"{tag}/{n} ({role})");proof+=1
dump_json(ROOT/"workspace/chr_usage.json",{"source_sha256":sha256(ROM),"verified_bank_snapshots":proof,"banks":{str(i):sorted(usage[i]) for i in range(128)}})
print("CHR usages",sum(bool(usage[i]) for i in range(128)),"/128 banks observed,",proof,"matching snapshots")
