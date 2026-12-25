"""Recheck exported reference fix against original captures and compare the actual game."""
from pathlib import Path
import json,csv,sys,subprocess,io
from PIL import Image,ImageDraw
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from stage_assets import tile_addr
from stage_codec import decode_stream
from panorama_fit import la_logo_cells
from patch_gen import apply_ips
p=ROOT/'build/reference_fix/validated';rom=(p/'Garden_Fidelity.nes').read_bytes();orig=(ROOT/'rom/original.nes').read_bytes()
assert apply_ips(orig,(p/'Garden_Fidelity.ips').read_bytes())==rom
s=json.loads((ROOT/'workspace/stage_layout.json').read_text())['stages'][4];n=bytearray(2048);root=True
for ch in s['nametable']['streams']:
 if root:
  dst=int(ch['ppu_offset_hex'],16);plain,_=decode_stream(rom[16:131088],int(ch['cpu_pointer_hex'],16),[2,3,14,15],dst)
  n[dst-0x2000:dst-0x2000+len(plain)]=plain
 root=bytes.fromhex(ch['chain_hex'])[2]==0
proof={'ips_bit_exact':True,'controls':{},'views':{}}
for idx in [0,5]:
 tag=f'fidelity_validated_control_{idx}';base=f'p2_stage_{idx}'
 files=list((ROOT/'build/screenshots'/tag).glob('*.png'))
 assert len(files)==6
 for f in files:assert np.array_equal(np.asarray(Image.open(f)),np.asarray(Image.open(ROOT/'build/screenshots'/base/f.name)))
 proof['controls'][idx]=len(files)
for item in s['proof_views']['4']:
 view=item['view'];sc=item['scroll_x']
 a=np.asarray(Image.open(ROOT/f'build/screenshots/p2_stage_4/{view}.png').convert('RGB'));b=np.asarray(Image.open(ROOT/f'build/screenshots/fidelity_validated_la/{view}.png').convert('RGB'))
 mask=((np.arange(256)+sc>=40)&(np.arange(256)+sc<352));diff=int(np.any(a!=b,axis=2)[120:][:,mask].sum());assert diff==0
 ram=(ROOT/f'workspace/traces/fidelity_validated_la_{view}_ram.bin').read_bytes();assert ram[0x31e:0x322]==bytes([20,21,122,123])
 v=(ROOT/f'workspace/traces/fidelity_validated_la_{view}_vram.bin').read_bytes()[0x2000:0x2800]
 matches=sum(v[tile_addr(*xy)]==n[tile_addr(*xy)] for xy in la_logo_cells(s))
 proof['views'][view]={'court_different_pixels':diff,'logo_tiles_equal':matches}
restored=0;records=0
for r in csv.DictReader(open(ROOT/'workspace/traces/fidelity_validated_la_ppu.csv')):
 if r['reg']=='2007' and r['pc']=='96FC':
  a=int(r['ppu_candidate'])-0x2000
  if 0<=a<2048:
   x=(a//1024)*32+(a%32);y=(a%1024)//32
   if (x,y) in la_logo_cells(s):
    records+=1
    if int(r['value'],16)==n[a]:restored+=1
proof['restoration_writes_match']=restored;proof['restoration_writes_total']=records;assert restored>0
# Post-point attribute restoration is exact to the static nametable.
from panorama_fit import LA_AUDIT
attrs={a:n[a-0x2000] for a in LA_AUDIT['attr_restore_ppu_addresses']}
assert rom[16+LA_AUDIT['attr_restore_prg_offset']:16+LA_AUDIT['attr_restore_prg_offset']+6]==bytes(attrs.values())
for view in ('center','view1','view2','view4'):
 v=(ROOT/f'workspace/traces/fidelity_validated_la_{view}_vram.bin').read_bytes()
 assert all(v[a]==b for a,b in attrs.items()),view
proof['attribute_restore_exact_views']=4

t=np.asarray(Image.open(p/'target.png').convert('RGB'),dtype=float)
a=np.asarray(Image.open(ROOT/'build/reference_ui/los_angeles_smooth_false.png').convert('RGB').crop((0,0,392,240)),dtype=float)
b=np.asarray(Image.open(p/'rendered.png').convert('RGB').crop((0,0,392,240)),dtype=float)
def rmse(a,b):return round(float(np.sqrt(np.mean((a-b)**2))),2)
proof['common_target_rmse']={'before':rmse(a,t),'after':rmse(b,t),'crowd_before':rmse(a[72:96],t[72:96]),'crowd_after':rmse(b[72:96],t[72:96]),'casing_before':rmse(a[64:112,160:240],t[64:112,160:240]),'casing_after':rmse(b[64:112,160:240],t[64:112,160:240])}
def frame(file):
 raw=subprocess.check_output(['ffmpeg','-v','error','-ss','9','-i',str(file),'-frames:v','1','-vf','crop=768:720:0:56,scale=256:240:flags=neighbor','-f','image2pipe','-vcodec','png','-threads','1','-'])
 return Image.open(io.BytesIO(raw)).convert('RGB')
old=frame(ROOT/'build/reference_ui/video/vs.mp4');new=frame(p/'Garden_Fidelity_Gameplay.mp4')
canvas=Image.new('RGB',(784,528),'#141b25');d=ImageDraw.Draw(canvas)
d.text((8,6),'IMAGE FOURNIE - PANORAMA',fill='white');d.text((400,6),'NOUVEAU RENDU ROM - PANORAMA',fill='white')
canvas.paste(Image.open(p/'target.png').convert('RGB'),(0,24));canvas.paste(Image.open(p/'rendered.png').crop((0,0,392,240)),(392,24))
d.text((8,270),'AVANT - FCEUX, MEME INSTANT',fill='white');d.text((400,270),'APRES - FCEUX, MEME INSTANT',fill='white')
canvas.paste(old,(68,288));canvas.paste(new,(460,288))
canvas.resize((1568,1056),Image.Resampling.NEAREST).save(p/'Garden_Fidelity_Comparatif.png')
(p/'validation.json').write_text(json.dumps(proof,indent=2));print(json.dumps(proof,indent=2))
