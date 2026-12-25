"""Audit data-only isolated LA bank mapping, blank banks and runtime tile ids."""
import csv,json,re,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];rom=(ROOT/'rom/original.nes').read_bytes();prg=rom[16:131088];chr=rom[131088:]
sha=hashlib.sha256(rom).hexdigest()
assert prg[0x4020:0x4046].hex()=='050aa8b971808531b972808532a000b1318d1e03c8b1318d1f03c8b1318d2003c8b1318d2103'
pointers=[int.from_bytes(prg[0x4071+2*i:0x4073+2*i],'little') for i in range(52)]
assert pointers[4]==0x8151 and pointers.count(0x8151)==1
assert prg[0x4151:0x4156]==bytes([20,21,4,10,4])
for tag in ['p2_stage_4_center','p2_vs_match_4_match']:
 r=(ROOT/'workspace/traces'/f'{tag}_ram.bin').read_bytes();assert r[0x507]==4 and r[0x31e:0x322]==bytes([20,21,4,10])
assert all(chr[b*1024:(b+1)*1024]==bytes(1024) for b in (122,123))
assert all(not {122,123}&set(prg[0x4000+p-0x8000:0x4004+p-0x8000]) for p in pointers)
# Audit every actual mapper write across all existing evidence.
# Source-ROM sessions only. Re-running after this feature has been tested
# must not mistake the new patched-ROM bank writes for original usage.
baseline_tags=['phase0','team_scan','affiliations_slow','vs_state','p3_team_probe','p3_state_probe','american_final_probe','world_final_probe','victory_probe','p2_vs_names']+[f'p2_stage_{i}' for i in range(13)]+[f'p2_vs_match_{i}' for i in range(6)]
files=[ROOT/'workspace/traces'/f'{tag}_ppu.csv' for tag in baseline_tags if (ROOT/'workspace/traces'/f'{tag}_ppu.csv').exists()];hits=[]
for f in files:
 reg=0
 for r in csv.DictReader(f.open()):
  if r['reg']=='8000':reg=int(r['value'],16)&7
  if r['reg']=='8001' and reg<6:
   n=int(r['value'],16);bs=(n&~1,(n&~1)+1) if reg<2 else (n,)
   if {122,123}&set(bs):hits.append(f.name)
assert not hits,hits
reserved=set();crowd=set();crowd_positions=set()
for tag in ['p2_stage_4','p2_vs_match_4','american_final_probe']:
 for r in csv.DictReader((ROOT/f'workspace/traces/{tag}_ppu.csv').open()):
  a=int(r['ppu_candidate'])-0x2000
  if r['reg']!='2007' or not 0<=a<2048 or a%1024>=960 or int(r['frame'])<733 or r['pc'] in ('847B','848C','84A5','84C6','EA3D','EA5A'):continue
  n=int(r['value'],16)
  if r['pc']=='9C67':
   crowd.add(n);crowd_positions.add((a//1024*32+a%32,a%1024//32))
  else:reserved.add(n)
assert crowd==set(range(0xc4,0xcc))|set(range(0xd4,0xdc))
assert not crowd&reserved
data={'source_sha256':sha,'stage':'los_angeles','table_prg_offset':0x4153,'old_banks':[4,10],'new_banks':[122,123],'all_trace_files':len(files),'protected_runtime_ids':sorted(reserved),'crowd_ids':sorted(crowd),'crowd_positions':sorted(crowd_positions)}
# Separate original restoration record, independently confirmed by the
# read-only 96F9 hook (source pointer $92E2 on the LA stage).
import sys
sys.path.insert(0,str(ROOT/'tools'));from stage_assets import tile_addr
s=json.loads((ROOT/'workspace/stage_layout.json').read_text())['stages'][4]
nt=bytes.fromhex(s['nametable']['decoded_hex']);a=0x152e2
expected=bytes(nt[tile_addr(x,y)] for y in range(10,22) for x in range(20,30))
assert prg[a:a+120]==expected and prg.count(bytes.fromhex('e292'))==1 and prg[0x1504b:0x1504d]==bytes.fromhex('e292')
log=ROOT/'build/reference_fix/restore_audit/restore_audit.txt'
if log.exists():
 for line in log.read_text().splitlines():
  _,ptr,y,v,_=line.split()
  if ptr=='92e2':assert prg[a+int(y,16)]==int(v,16)
data.update(restore_prg_offset=a,restore_pointer_prg_offset=0x1504b,restore_width=10,restore_height=12,restore_x=20,restore_y=10,restore_original_hex=expected.hex())
a=0x155b2;pointer=0x1505d+8*2
addrs=[0x23d5,0x23d6,0x23d7,0x23dd,0x23de,0x23df]
assert prg[pointer:pointer+2]==bytes.fromhex('b295') and prg[0x1505d:0x1507f].count(bytes.fromhex('b295'))==1
assert prg[a:a+6]==bytes(nt[x-0x2000] for x in addrs)
log=ROOT/'build/reference_fix/attr_audit/restore_audit.txt'
if log.exists():
 for line in log.read_text().splitlines():
  if line.startswith('ATTR') and line.split()[2]=='95b2':
   _,_,_,y,v=line.split();assert prg[a+int(y,16)]==int(v,16)
data.update(attr_restore_prg_offset=a,attr_restore_pointer_prg_offset=pointer,attr_restore_ppu_addresses=addrs,attr_restore_original_hex=prg[a:a+6].hex())
(ROOT/'workspace/la_fidelity_audit.json').write_text(json.dumps(data,indent=2));print(json.dumps({k:v for k,v in data.items() if k!='crowd_positions'},indent=2))
