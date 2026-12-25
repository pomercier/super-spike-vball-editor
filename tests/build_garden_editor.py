"""Generate an original garden stadium composition, constrained by the editor.
The screenshot reference was visible but the file could not be materialized;
no sprite extraction or reproduction of third-party characters is performed.
"""
import sys, json, base64, io, hashlib, itertools
from pathlib import Path
from PIL import Image, ImageDraw
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'web_editor'))
from server import app, SHA, STAGES, PALETTE, ORIGINAL
from patch_gen import apply_ips
OUT=ROOT/'build/garden_editor';OUT.mkdir(exist_ok=True)
c=app.test_client()
S=STAGES['los_angeles']
# Sky, green, white, orange/brown; only indices authorized by the editor.
p=S['palettes']['original_16_bytes_hex'].copy();p[2]='07'
P=[PALETTE[int(a,16)] for a in p]
def enc(im):
    buf=io.BytesIO();im.save(buf,format='PNG');return 'data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
def tilepaste(canvas,t,x,y):canvas.paste(t,(x,y))
def blank(q,k=3):return Image.new('RGB',(16,16),P[q*4+k])
def feature(q,fn,bg=3):
    im=blank(q,bg);fn(ImageDraw.Draw(im),P[q*4:q*4+4]);return im
def artwork(level,variant):
    # Palette 3 = black, green, white, blue. Palette 0 = black, blue, brown, orange.
    sky=P[15];green=P[13];white=P[14];black=P[12]
    blue=P[1];brick=P[3];mortar=P[2]
    canvas=Image.new('RGB',(512,240),sky);d=ImageDraw.Draw(canvas)
    # The reference calls for a continuous blue sky with distant clouds and vegetation.
    # Clouds are original pixel art and use the same small set of repeated blocks.
    cloud=Image.new('RGB',(32,16),sky);a=ImageDraw.Draw(cloud)
    a.polygon([(1,12),(1,8),(5,4),(9,4),(12,1),(19,1),(23,5),(27,5),(30,8),(30,12),(27,14),(4,14)],fill=white)
    a.line([(1,12),(1,8),(5,4),(9,4),(12,1),(19,1),(23,5),(27,5),(30,8),(30,12),(27,14),(4,14),(1,12)],fill=black,width=1)
    a.line([(5,11),(10,13),(17,11),(23,13),(28,11)],fill=blue,width=1)
    cloud_alt=cloud.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if level<=2:
        for x,y in [(0,0),(64,16),(128,0),(240,0),(304,16),(368,0)]:
            tilepaste(canvas,cloud if variant%2==0 else cloud_alt,x,y)
    else:
        for x in (16,96,256,336):
            d.rectangle((x,8,x+23,13),fill=white);d.rectangle((x+8,2,x+15,7),fill=white)
    # Rolling hills. Carefully aligned to 16x16 attribute cells.
    # A two-level silhouette is less costly than individual noisy pixels.
    for cx in (32,128,272,368):
        a=16 if level<=1 else 8
        d.polygon([(cx-32,63),(cx-16,47),(cx-a//2,32),(cx+a//2,32),(cx+16,47),(cx+32,63)],fill=green)
        if level<=1:
            for px,py in [(cx-8,47),(cx+7,52),(cx-16,57)]:
                d.rectangle((px,py,px+1,py+3),fill=black)
    d.rectangle((0,64,391,71),fill=green)
    # Fine decorative grass, only repeating patterns.
    if level<=1:
        for x in range(0,392,8):
            d.point((x+1,66),fill=black);d.point((x+5,69),fill=black)
        for cx in (32,128,272,368):
            d.line([(cx-32,63),(cx-16,47),(cx-8,32),(cx+8,32),(cx+16,47),(cx+32,63)],fill=black,width=1)
    # Original red-brick garden pavilion with arches and crenellations; not copied from a game.
    # Sky uses palette 0 here; both palettes share the same blue.
    if level<=2:
        start=256 if variant%2==0 else 288
        # 48x48 pavilion, tiled brick rhythm and dark arched entrance.
        d.rectangle((start,32,start+47,63),fill=brick)
        for yy in range(32,64,4):
            d.line((start,yy,start+47,yy),fill=mortar)
            for xx in range(start+((yy//4)%2)*4,start+48,8):
                d.line((xx,yy,xx,yy+3),fill=mortar)
        for xx in (start,start+16,start+32):
            d.rectangle((xx,24,xx+7,31),fill=brick)
            d.line((xx,27,xx+7,27),fill=mortar)
        d.rectangle((start+16,48,start+31,63),fill=black)
        d.rectangle((start+20,44,start+27,47),fill=black)
    # A pair of original garden pillars (no copied game-specific objects).
    if level<=1:
        for x in (96,336):
            d.rectangle((x+4,40,x+11,63),fill=green);d.rectangle((x+4,40,x+5,63),fill=white)
            d.rectangle((x,40,x+15,43),fill=green);d.line((x,40,x+15,40),fill=white)
    # Keep visual texture of crowd and court. Allow safe sponsor cells only in selected variants.
    if variant==0:
        # Distinct original banners: sand and blue volleyball emblems.
        d.rectangle((40,96,151,111),fill=white);d.rectangle((248,96,351,111),fill=white)
        for x in range(40,352,24):
            if 136<=x<248:continue
            d.rectangle((x,96,x+23,111),fill=white)
            d.ellipse((x+6,98,x+17,109),fill=blue,outline=black)
            d.line((x+9,99,x+14,108),fill=white,width=1)
            d.line((x+7,104,x+15,101),fill=white,width=1)
    mask=Image.open(ROOT/S['editable_mask_png']).convert('L')
    overlay=Image.new('RGBA',canvas.size)
    # Cut whole tiles and preserve scoreboard, protected borders and live HUD.
    safe={tuple(v) for v in S['nametable']['editable_cells']}
    for x,y in safe:
        if y>=9 and not (variant==0 and 12<=y<14):continue
        if level>=4 and x>=32 and y>=4:continue
        crop=canvas.crop((x*8,y*8,x*8+8,y*8+8))
        overlay.paste(crop,(x*8,y*8))
    return overlay
def main():
    for level,variant in itertools.product(range(5),range(2)):
        im=artwork(level,variant)
        im.save(OUT/f'target_{level}_{variant}.png')
        project={'source_sha256':SHA,'expert':False,'stages':{'los_angeles':{'name':'GARDEN','palette':p,'image_kind':'overlay','mode':'full_nametable','image':enc(im)}}}
        r=c.post('/api/compile',json=project)
        if r.status_code!=200:
            print('REFUS',level,variant,r.json.get('error'),flush=True);continue
        j=r.json;rom=base64.b64decode(j['rom']);patch=base64.b64decode(j['patch'])
        assert apply_ips(ORIGINAL,patch)==rom
        (OUT/'Garden_Stadium.nes').write_bytes(rom);(OUT/'Garden_Stadium.ips').write_bytes(patch)
        (OUT/'project.json').write_text(json.dumps(project,indent=2));(OUT/'diff_report.json').write_text(json.dumps(j['report'],indent=2))
        x=c.post('/api/preview',json={'project':project,'kind':'stage','id':'los_angeles'})
        assert x.status_code==200,x.json
        (OUT/'preview.png').write_bytes(base64.b64decode(x.json['image'].split(',')[1]))
        print('PASS',level,variant,j['report']['total_bytes_changed'],hashlib.sha256(rom).hexdigest(),flush=True)
        return
    raise RuntimeError('No feasible candidate')
if __name__=='__main__':main()
