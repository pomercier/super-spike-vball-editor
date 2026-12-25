"""Original sci-fi art pack built wholly via Spike Studio's public local API."""
import sys,json,base64,io,math,hashlib
from pathlib import Path
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'web_editor'))
from server import app,SHA,STAGES,GROUPS,PALETTE,ORIGINAL
from patch_gen import apply_ips
OUT=ROOT/'build/extreme_editor';OUT.mkdir(exist_ok=True)
client=app.test_client()
BASE={'source_sha256':SHA,'expert':False,'stages':{},'screens':{},'teams':{},'affiliations':{}}
def url(im):
    b=io.BytesIO();im.save(b,format='PNG');return 'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()
def request(p):
    r=client.post('/api/compile',json=p)
    return r.status_code,r.json
def palette_stage(s,i):
    p=s['palettes']['original_16_bytes_hex'].copy()
    for j,k in enumerate(s['palettes']['editable_indices']):p[k]=['14','2c','24'][j%3]
    return p
def palette_screen(g,i):
    records={}
    for r in g['palette_records']:
        p=bytearray.fromhex(r['original_hex'])
        # Cyan, lavender, magenta, deep blue; preserve all protected indices.
        for k in r['editable_indices']:p[k]=[0x0f,0x30,0x2c,0x14][k%4] if i%2==0 else [0x0f,0x30,0x28,0x12][k%4]
        records[r['prg_offset_hex']]=p.hex()
    return records
def rgba_from_index(pic,pal,mask):
    im=Image.new('RGBA',pic.size)
    im.putdata([(*PALETTE[pal[a]],255 if b else 0) for a,b in zip(pic.getdata(),mask.getdata())])
    return im
def stage_art(s,i,level,p):
    # Original pixel-art scenery, drawn on a tile-scaled grid for compression.
    im=Image.new('L',(512,240),0);d=ImageDraw.Draw(im)
    if level==0:
        # Geometric orbital skyline, planets, antenna towers; low-frequency repetitive texture.
        cx=48+((i*47)%280);cy=24;radius=16+(i%3)*8
        d.ellipse((cx-radius,cy-radius,cx+radius-1,cy+radius-1),fill=2)
        d.rectangle((cx-radius-16,cy-2,cx+radius+16,cy+1),fill=1)
        for x in range(8,392,64):
            d.rectangle((x+(i%3)*8,8+8*((x//64+i)%3),x+(i%3)*8+1,9+8*((x//64+i)%3)),fill=1)
        for x in range(0,392,32):
            h=(2+(x//32+i)%4)*8
            d.rectangle((x,88-h,x+23,87),fill=3)
            if i%3==0:d.polygon([(x,88-h),(x+12,80-h),(x+23,88-h)],fill=2)
            for y in range(88-h+4,84,8):
                for xx in (x+4,x+12):d.rectangle((xx,y,xx+2,y+2),fill=1)
        d.rectangle((0,88,391,95),fill=2)
        d.rectangle((0,96,391,111),fill=3)
        for x in range(0,392,16):d.rectangle((x+2,100,x+13,107),fill=1)
    else:
        # Banded landscape with large repeated tile-sized geometry; progressively less entropy.
        for x in range(0,392,32 if level==1 else 64):
            h=(2+((x//32+i)%3))*8 if level==1 else 24
            d.rectangle((x,88-h,x+23 if level==1 else x+47,87),fill=3)
            d.rectangle((x+8,88-h,x+15,87),fill=2)
        d.rectangle((0,88,391,95),fill=2);d.rectangle((0,96,391,111),fill=1)
        if level==1:d.rectangle((64,8,95,31),fill=2)
    # Select RGB palette with good contrast in group 0; quantizer chooses legal quadrant palette.
    pal=[int(x,16) for x in p[:4]]
    return rgba_from_index(im,pal,Image.open(ROOT/s['editable_mask_png']).convert('L'))
def sheet_stage(s,p,i):
    im=Image.open(ROOT/s['chr_sheet_png']).convert('RGB')
    # All proven-safe physical tiles, no change to existing nametable mapping.
    for item in s['safe_chr_tiles']:
        t=item['tile_id'];q=item['palette_index'];palette=[PALETTE[int(v,16)] for v in p[q*4:q*4+4]]
        a=Image.new('RGB',(8,8),palette[0]);d=ImageDraw.Draw(a)
        d.rectangle((0,0,7,7),outline=palette[2]);d.line((0,7,7,0),fill=palette[3],width=2)
        if (t+i)%2:d.rectangle((2,2,5,5),fill=palette[1])
        im.paste(a,(t%16*8,t//16*8))
    return im
def screen_art(g,i,level,palettes):
    x,y,w,h=[v*8 for v in g['rect_tiles']]
    im=Image.new('L',(256,240),0);d=ImageDraw.Draw(im)
    if g['id']=='map':
        # Original circuit-grid map; all cursor coordinates remain untouched by the engine.
        d.rectangle((x,y,x+w-1,y+h-1),fill=3)
        for yy in range(y+8,y+h,16):d.line((x,yy,x+w-1,yy),fill=0,width=2)
        for xx in range(x+8,x+w,16):d.line((xx,y,xx,y+h-1),fill=0,width=2)
        for xx,yy in ((x+32,y+16),(x+80,y+48),(x+128,y+24),(x+176,y+64)):
            d.rectangle((xx,yy,xx+15,yy+15),fill=2);d.rectangle((xx+4,yy+4,xx+11,yy+11),fill=1)
    else:
        # Big robot helmet/alien mask, distinct visor/accent per team, original art.
        cx=x+w//2
        d.rectangle((x,y,x+w-1,y+h-1),fill=3)
        d.rectangle((x+8,y+8,x+w-9,y+h-9),fill=0)
        d.polygon([(cx-40,y+56),(cx-40,y+24),(cx-24,y+8),(cx+24,y+8),(cx+40,y+24),(cx+40,y+56),(cx+24,y+72),(cx-24,y+72)],fill=2)
        d.rectangle((cx-32,y+24,cx+31,y+39),fill=0)
        d.rectangle((cx-24,y+28,cx-9,y+35),fill=1);d.rectangle((cx+8,y+28,cx+23,y+35),fill=1)
        d.rectangle((cx-16,y+48,cx+15,y+55),fill=0)
        if level==0:
            d.rectangle((cx-4,y+3,cx+3,y+15),fill=1)
            for xx in range(cx-24,cx+25,16):d.rectangle((xx,y+60,xx+7,y+63),fill=1)
        if level>=2:
            d.rectangle((x,y,x+w-1,y+h-1),fill=0);d.rectangle((cx-32,y+16,cx+31,y+63),fill=2)
            d.rectangle((cx-24,y+32,cx+23,y+39),fill=1)
    if g['id']=='map' and level>=1:
        d.rectangle((x,y,x+w-1,y+h-1),fill=0)
        for yy in range(y,y+h,24):d.rectangle((x,yy,x+w-1,yy+7),fill=2)
        if level==1:
            for xx in range(x+16,x+w-16,32):d.rectangle((xx,y+16,xx+7,y+h-17),fill=1)
    p=bytes.fromhex(next(iter(palettes.values())))
    return rgba_from_index(im,list(p[:4]),Image.open(ROOT/g['mask_png']).convert('L'))
def sheet_screen(g,palettes,i):
    im=Image.open(ROOT/g['sheet_png']).convert('RGB')
    p=bytes.fromhex(next(iter(palettes.values())))
    for item in g['safe_tiles']:
        t=item['tile_id'];q=min(item['palettes_used'],default=0)
        a=Image.new('RGB',(8,8),PALETTE[p[q*4]]);d=ImageDraw.Draw(a)
        d.rectangle((0,0,7,7),outline=PALETTE[p[q*4+2]]);d.line((0,7,7,0),fill=PALETTE[p[q*4+3]],width=2)
        if (t+i)%2:d.rectangle((2,2,5,5),fill=PALETTE[p[q*4+1]])
        im.paste(a,(t%16*8,t//16*8))
    return im
def main():
    proj=json.loads(json.dumps(BASE))
    names=['ORBIT','NEBULA','NEXUS','STAR CITY','CYBER DOME','LUNA']
    results=[]
    for kind,items in [('stages',STAGES),('screens',GROUPS)]:
        for i,(id,s) in enumerate(items.items()):
            p=palette_stage(s,i) if kind=='stages' else palette_screen(s,i)
            opt={'palette':p} if kind=='stages' else {'palettes':p}
            if kind=='stages' and s['name']['editable']:opt['name']=names[i]
            success=False
            for level in range(4):
                if level==3:
                    art=sheet_stage(s,p,i) if kind=='stages' else sheet_screen(s,p,i)
                    mode='tile_swap';image_kind='sheet'
                else:
                    art=stage_art(s,i,level,p) if kind=='stages' else screen_art(s,i,level,p)
                    mode='full_nametable';image_kind='overlay'
                v={**opt,'mode':mode,'image_kind':image_kind,'image':url(art)}
                # Test independently, then combine (shared-resource constraints remain enforced).
                trial=json.loads(json.dumps(BASE));trial[kind][id]=v
                status,j=request(trial)
                if status==200:
                    proj[kind][id]=v;art.save(OUT/(id+'_art.png'))
                    results.append({'id':id,'kind':kind,'level':level,'bytes':j['report']['total_bytes_changed']})
                    print('PASS',id,level,j['report']['total_bytes_changed'],flush=True);success=True;break
                print('REFUS',id,level,j.get('error'),flush=True)
            if not success:raise RuntimeError(id)
    status,j=request(proj)
    if status!=200:raise RuntimeError(j)
    rom=base64.b64decode(j['rom']);patch=base64.b64decode(j['patch'])
    assert len(rom)==len(ORIGINAL) and apply_ips(ORIGINAL,patch)==rom
    for f,b in [('Spike_Orbital_Extreme.nes',rom),('Spike_Orbital_Extreme.ips',patch)]:(OUT/f).write_bytes(b)
    for f,v in [('project.json',proj),('diff_report.json',j['report']),('art_results.json',results)]:(OUT/f).write_text(json.dumps(v,indent=2))
    for kind,items in [('stage',STAGES),('screen',GROUPS)]:
        for id in items:
            r=client.post('/api/preview',json={'project':proj,'kind':kind,'id':id})
            assert r.status_code==200,r.json
            (OUT/(id+'_preview.png')).write_bytes(base64.b64decode(r.json['image'].split(',')[1]))
    print('TOTAL',j['report']['total_bytes_changed'],hashlib.sha256(rom).hexdigest(),flush=True)
if __name__=='__main__':main()
