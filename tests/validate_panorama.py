"""Reproducible benchmark on original synthetic art; no reference file imitation.
Also supports a locally supplied user image path; no external asset download.
"""
import sys,base64,json,io,time
from pathlib import Path
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'web_editor'))
from server import app,SHA,ORIGINAL
from patch_gen import apply_ips
OUT=ROOT/'build/panorama';OUT.mkdir(exist_ok=True)
def data(im):
    b=io.BytesIO();im.save(b,format='PNG');return 'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()
def original_fixture():
    # Original stadium art for a demanding end-to-end benchmark. No licensed
    # characters, game icons or tile extraction. The existing local game's
    # court and live HUD geometry are retained as alignment guides.
    im=Image.open(ROOT/'assets/stages/los_angeles_ref.png').convert('RGB').crop((0,0,392,240))
    d=ImageDraw.Draw(im);sky='#6297ed';green='#3baf42';dark='#12562e';light='#95de55';cloud='#fffdf4';shadow='#9dc9da'
    d.rectangle((0,0,391,67),fill=sky)
    for x,y in [(0,7),(58,18),(127,3),(241,10),(303,3),(359,18)]:
        points=[(x,y+10),(x+2,y+6),(x+7,y+6),(x+11,y+1),(x+17,y+1),(x+21,y+5),(x+26,y+3),(x+31,y+7),(x+33,y+11),(x+28,y+14),(x+5,y+14)]
        d.polygon(points,fill=cloud,outline='#284465');d.line([(x+4,y+12),(x+10,y+13),(x+15,y+11),(x+22,y+13),(x+29,y+11)],fill=shadow)
    # Layered green hills, flowerbeds and grass.
    for cx,cy in [(26,51),(126,56),(343,49),(386,59)]:
        d.polygon([(cx-29,68),(cx-20,61),(cx-8,cy),(cx+2,cy-4),(cx+13,cy+1),(cx+24,61),(cx+29,68)],fill=green,outline=dark)
        d.line([(cx-20,61),(cx-8,cy),(cx+2,cy-4)],fill=light,width=2)
        for j in range(3):
            xx=cx-9+j*8;yy=cy+6+(j%2)*4;d.line((xx,yy,xx-1,yy+3),fill=dark,width=2)
    d.rectangle((0,66,391,71),fill=light);d.line((0,66,391,66),fill=dark,width=1)
    for x in range(0,392,5):
        d.point((x,68),fill=green);d.point((x+2,71),fill=dark)
    # Original garden pavilion, roofed brick arcade and flags.
    x=268
    d.rectangle((x,36,x+47,65),fill='#d57a39',outline='#512d26')
    for y in range(38,66,4):
        d.line((x,y,x+47,y),fill='#874829')
        for xx in range(x+(y%8)//2,x+48,8):d.line((xx,y,xx,y+3),fill='#874829')
    d.polygon([(x-4,36),(x+6,24),(x+24,20),(x+42,24),(x+51,36)],fill='#913b2d',outline='#512d26')
    for xx in (x+6,x+20,x+34):
        d.rectangle((xx,48,xx+8,65),fill='#442626');d.rectangle((xx+2,45,xx+6,47),fill='#442626')
        d.line((xx-1,48,xx-1,65),fill='#f4c478')
    for x,y in [(93,37),(338,34)]:
        d.rectangle((x+3,y,x+7,65),fill='#b49359',outline='#4d392c')
        d.polygon([(x+8,y),(x+20,y+4),(x+14,y+8),(x+8,y+8)],fill='#e2bd35',outline='#753b30')
        d.rectangle((x,y-2,x+10,y+2),fill='#d2b17e',outline='#61412c')
    for x in [51,114,254,326,376]:
        d.rectangle((x,63,x+1,65),fill=dark);d.ellipse((x-2,59,x+3,64),fill='#e6bc34',outline='#bf6032')
    # Crowd of original geometric spectator faces with distinct jerseys.
    d.rectangle((0,72,391,95),fill='#221f35')
    jerseys=['#d24b35','#57b34a','#416eb7','#e3ac38']
    for y in (72,84):
        for i,x in enumerate(range(-4,392,12)):
            col=jerseys[(i+(y//12))%4]
            d.rectangle((x+2,y+5,x+10,y+11),fill=col,outline='#1b2631')
            d.rectangle((x+4,y+1,x+8,y+6),fill='#f5c98d',outline='#38292b')
            d.rectangle((x+3,y,x+9,y+2),fill='#633b28')
            d.point((x+5,y+4),fill='#232131');d.point((x+7,y+4),fill='#232131')
            d.line((x+4,y+8,x+8,y+8),fill='#fff7df')
    # Original sports logo/banner, repeating with clean margins.
    for start,end in [(40,152),(248,352)]:
        d.rectangle((start,96,end-1,111),fill='#fffdf4')
        for x in range(start+3,end-12,20):
            d.ellipse((x,98,x+11,109),fill='#ebb643',outline='#40302e')
            d.line((x+3,99,x+8,108),fill='#fffdf4');d.line((x+1,104,x+9,102),fill='#fffdf4')
    # Original scoreboard casing. Live digits remain original, not drawn.
    ref=Image.open(ROOT/'assets/stages/los_angeles_ref.png').convert('RGB')
    im.paste(ref.crop((160,16,240,112)),(160,16))
    # Replace only green casing colors in target (not digits). 
    return im

def make_fixture():
    im=original_fixture()
    a=im.load()
    # Existing bright green housing only; preserve line art and numerals.
    for y in range(16,112):
        for x in range(160,240):
            r,g,b=a[x,y]
            if g>r+50 and g>b+30:a[x,y]=(213,42,33)
    large=im.resize((1176,720),Image.Resampling.NEAREST)
    border=Image.new('RGB',(1192,736),'#090909');border.paste(large,(8,8))
    return border

def main():
    target=Image.open(sys.argv[1]) if len(sys.argv)>1 else make_fixture()
    target.save(OUT/'benchmark_input.png')
    q={'source_sha256':SHA,'expert':False,'stages':{'los_angeles':{'name':'GARDEN CUP','image_kind':'panorama','mode':'panorama','image':data(target),'panorama_options':{'trim':True,'auto_palette':True,'expanded':True}}}}
    c=app.test_client();start=time.monotonic();r=c.post('/api/compile',json=q)
    assert r.status_code==200,r.json
    j=r.json;rom=base64.b64decode(j['rom']);patch=base64.b64decode(j['patch']);assert apply_ips(ORIGINAL,patch)==rom
    (OUT/'Panorama_Stadium.nes').write_bytes(rom);(OUT/'Panorama_Stadium.ips').write_bytes(patch)
    (OUT/'project.json').write_text(json.dumps(q,indent=2));(OUT/'diff_report.json').write_text(json.dumps(j['report'],indent=2))
    r=c.post('/api/preview',json={'project':q,'kind':'stage','id':'los_angeles'})
    assert r.status_code==200,r.json
    assert r.json['report']==j['report']
    for key,name in [('image','rendered.png'),('target','target.png')]:
        (OUT/name).write_bytes(base64.b64decode(r.json[key].split(',')[1]))
    m=j['report']['panoramas']['los_angeles'];print(json.dumps(m,indent=2),flush=True);print('elapsed',time.monotonic()-start,flush=True)
    assert m['rmse_editable']<m['rmse_original_editable']
    # Baseline naive import of the exact same image for comparison: may reject.
    old={'source_sha256':SHA,'stages':{'los_angeles':{'image_kind':'photo','mode':'full_nametable','region':[0,0,392,112],'detail':1,'image':data(target)}}}
    a=c.post('/api/compile',json=old)
    print('Old mode',a.status_code,a.json.get('error','accepted'),flush=True)
    (OUT/'benchmark.json').write_text(json.dumps({'metrics':m,'legacy_status':a.status_code,'legacy_error':a.json.get('error')},indent=2))
if __name__=='__main__':main()
