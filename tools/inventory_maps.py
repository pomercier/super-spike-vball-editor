"""Phase 3: audited screen groups, actual streamed PRG data, shared CHR and OAM."""
from common import *
from stage_codec import decode_stream,chunks_from_packets
from stage_assets import colors,decode_tile
from PIL import Image,ImageDraw
import csv,re,collections
ROM=SOURCE.read_bytes();H=validate_source(ROM);P=ROM[16:131088];CHR=ROM[131088:]
def csvrows(path):
    with Path(path).open(newline="") as f:yield from csv.DictReader(f)
def attr(nt,x,y):return (nt[960+(y//4)*8+x//4]>>((y%4//2)*4+(x%4//2)*2))&3
def inside(rect,x,y):
    a,b,w,h=rect;return a<=x<a+w and b<=y<b+h
def physical(banks,t):return H["chr_file_offset"]+banks[t//64]*1024+(t%64)*16
def scan_context(tag,view,page,banks,rect,group):
    v=(ROOT/f"workspace/traces/{tag}_{view}_vram.bin").read_bytes()
    ram=(ROOT/f"workspace/traces/{tag}_{view}_ram.bin").read_bytes()
    assert all(v[j*1024:(j+1)*1024]==CHR[b*1024:(b+1)*1024] for j,b in enumerate(banks))
    frame=int(re.search(rf"{view} frame=(\d+)",(ROOT/f"workspace/traces/{tag}_smoke.txt").read_text())[1])
    rows=[r for r in csvrows(ROOT/f"workspace/traces/{tag}_streams.csv") if int(r["frame"])<=frame]
    last=rows[-1]["frame"];rows=[r for r in rows if r["frame"]==last]
    chunks=[];roots=[];nt=v[page:page+1024];owner=set()
    decoded_writes=bytearray(); composed=bytearray(nt)
    for r in rows:
        b=[next(i for i in range(16) if P[i*8192:i*8192+32].hex()==r[k]) for k in ("bank8","bankA","bankC","bankE")]
        d=int(r["dest"],16);ptr=int(r["ptr"],16);plain,pk=decode_stream(P,ptr,b,d)
        decoded_writes.extend(plain)
        rel=d-page
        assert 0<=rel<1024 and rel+len(plain)<=2048,(tag,view,d,rel,len(plain))
        # State names are written dynamically after initial load; retain observed VRAM.
        for x,y in [(x,y) for y in range(30) for x in range(32) if inside(rect,x,y)]:
            pos=y*32+x
            if rel<=pos<rel+len(plain):assert nt[pos]==plain[pos-rel]
        composed[rel:min(1024,rel+len(plain))]=plain[:1024-rel]
        owner.update(range(rel,min(1024,rel+len(plain))))
        rchunks=chunks_from_packets(pk)
        roots.append({"ptr":ptr,"dest":d,"prg_banks":b,"chunks":rchunks})
        chunks+=rchunks
    assert composed[960:]==nt[960:],(tag,view,"attributes")
    # Actual writes in the last load frame plus spillover, before the next screen.
    lo=int(last);vals=bytes(int(r["value"],16) for r in csvrows(ROOT/f"workspace/traces/{tag}_ppu.csv") if lo<=int(r["frame"])<=lo+1 and r["reg"]=="2007" and r["pc"] in ("847B","848C","84A5","84C6"))
    assert vals==decoded_writes,(tag,view,len(vals),len(decoded_writes))
    cells=[[x,y] for y in range(30) for x in range(32) if inside(rect,x,y) and y*32+x in owner]
    assert len(cells)==rect[2]*rect[3]
    quadrants=[[x,y] for y in range(0,30,2) for x in range(0,32,2) if all(inside(rect,x+dx,y+dy) for dx in range(2) for dy in range(2)) and 960+(y//4)*8+x//4 in owner]
    pal=v[0x3f00:0x3f10];hits=[i for i in range(len(P)) if P.startswith(pal,i)];assert len(hits)==1
    scroll=[int(r["value"],16) for r in csvrows(ROOT/f"workspace/traces/{tag}_ppu.csv") if int(r["frame"])==frame and r["reg"]=="2005"]
    assert len(scroll)>=2
    sprites=[{"slot":k,"y":ram[0x200+4*k],"tile":ram[0x201+4*k],"attr":ram[0x202+4*k],"x":ram[0x203+4*k]} for k in range(64) if ram[0x200+4*k]<239]
    return {"id":tag+"_"+view,"group":group,"page":page,"rect_tiles":rect,"banks":banks,"nametable_hex":nt.hex(),"roots":roots,"cells":cells,"quadrants":quadrants,"palette_hex":pal.hex(),"palette_prg_offset_hex":hex(hits[0]),"oam_shadow_active":sprites,"scroll_x":scroll[-2],"scroll_y":scroll[-1],"frame":frame,"decoded_writes_verified":len(vals),"reference_trace":f"workspace/traces/{tag}_{view}_vram.bin"}
def render(nt,banks,pal,rom=ROM):
    image=Image.new("RGB",(256,240));rgb=colors()
    for y in range(30):
        for x in range(32):
            t=nt[y*32+x];off=physical(banks,t);q=attr(nt,x,y)
            tile=Image.new("RGB",(8,8));tile.putdata([rgb[pal[q*4+i]&63] for i in decode_tile(rom[off:off+16])]);image.paste(tile,(x*8,y*8))
    return image
def main():
    specs=[("map","Carte géographique",[("p3_state_probe","states",0x2000,[28,29,30,112])]+[(f"p2_stage_{i}","intro",0x2000,[28,29,30,31]) for i in range(5)],[3,8,26,12],[28,29,30])]
    for i,name in enumerate(["GEORGE / MURPHY","AL / JOHN","BILLY / JIMMY","ED / MICHAEL"]):
        b=52+4*(i//2);specs.append((f"portrait_{i+1}",name,[("p3_team_probe",f"t{i}",0x2400,list(range(b,b+4)))],[8,8,16,10],[b+2*(i%2),b+2*(i%2)+1]))
    for i,name in zip(range(5,12),["JAPAN","ITALY","AUSTRALIA","MEXICO","BRAZIL","US NAVY","USSR"]):
        b=32+2*(i-5);specs.append((f"intro_{i}",name,[(f"p2_stage_{i}","intro",0x2000,[b,b+1,46 if i<10 else 48,47 if i<10 else 49])],[8,10,16,10],[b,b+1]))
    contexts=[];groups=[]
    for gid,name,cs,rect,allowed in specs:
        contexts+= [scan_context(*c,rect,gid) for c in cs]
    # Collect physical tile usage in all audited screens; protect titles, text, frames.
    use=collections.defaultdict(set);usage_palette=collections.defaultdict(set)
    for c in contexts:
        n=bytes.fromhex(c["nametable_hex"])
        for y in range(30):
            for x in range(32):
                t=n[y*32+x];a=physical(c["banks"],t)
                use[a].add(c["group"] if inside(c["rect_tiles"],x,y) else "protected")
                if inside(c["rect_tiles"],x,y):usage_palette[(c["group"],a)].add(attr(n,x,y))
    for gid,name,cs,rect,allowed in specs:
        cc=[c for c in contexts if c["group"]==gid];bank0=cc[0]["banks"]
        slots=[]
        for t in range(256):
            if bank0[t//64] not in allowed:continue
            off=physical(bank0,t)
            if not all(physical(c["banks"],t)==off for c in cc):continue
            if use[off]-{gid}:continue
            slots.append({"tile_id":t,"chr_file_offset_hex":hex(off),"reserve":not use[off],"palettes_used":sorted(usage_palette[gid,off])})
        palette_groups={}
        for c in cc:
            off=c["palette_prg_offset_hex"];pal=bytes.fromhex(c["palette_hex"]);n=bytes.fromhex(c["nametable_hex"])
            blocked=set()
            for y in range(30):
                for x in range(32):
                    if inside(rect,x,y):continue
                    t=n[y*32+x];a=physical(c["banks"],t);q=attr(n,x,y)
                    blocked.update(q*4+k for k in set(decode_tile(ROM[a:a+16])))
            safe=set(range(16))-blocked-{0,4,8,12}
            if off in palette_groups:palette_groups[off]["editable_indices"]=sorted(set(palette_groups[off]["editable_indices"])&safe)
            else:palette_groups[off]={"prg_offset_hex":off,"original_hex":pal.hex(),"new_hex":pal.hex(),"editable_indices":sorted(safe)}
        # Reference derived locally from supplied ROM; editable template transparent.
        dest=ROOT/"assets/map";dest.mkdir(exist_ok=True)
        c=cc[0];im=render(bytes.fromhex(c["nametable_hex"]),c["banks"],bytes.fromhex(c["palette_hex"]))
        im.save(dest/f"{gid}_ref.png")
        mask=Image.new("L",(256,240))
        x,y,w,h=rect;mask.paste(255,(x*8,y*8,(x+w)*8,(y+h)*8));mask.save(dest/f"{gid}_mask.png")
        Image.new("RGBA",(256,240)).save(dest/f"{gid}_template.png")
        sheet=Image.new("RGB",(128,128));rgb=colors();pal=bytes.fromhex(c["palette_hex"])
        for t in slots:
            idx=t["tile_id"];o=int(t["chr_file_offset_hex"],16);q=min(t["palettes_used"],default=0)
            ti=Image.new("RGB",(8,8));ti.putdata([rgb[pal[q*4+i]&63] for i in decode_tile(ROM[o:o+16])]);sheet.paste(ti,(idx%16*8,idx//16*8))
        sheet.save(dest/f"{gid}_chr.png")
        groups.append({"id":gid,"name":name,"rect_tiles":rect,"contexts":cc,"allowed_banks":allowed,"safe_tiles":slots,"palette_records":list(palette_groups.values()),"reference_png":f"assets/map/{gid}_ref.png","template_png":f"assets/map/{gid}_template.png","mask_png":f"assets/map/{gid}_mask.png","sheet_png":f"assets/map/{gid}_chr.png","edit_mode":"none","custom_asset_png":None,"tile_sheet_png":None})
    positions={}
    # PRG table 0x1D41D: (Y,X) pairs. Confirm ALL 50 positions against
    # visible cursor captures; blink frames can hide OAM Y at 0xF0.
    for i in range(50):
        r=(ROOT/f"workspace/traces/p3_cursor_visible_p1_state_{i:02d}_ram.bin").read_bytes()
        yy,xx=P[0x1d41d+2*i:0x1d41f+2*i]
        assert r[0x7f]==i and r[0x200]==yy and r[0x203]==xx and yy<239,(i,yy,xx,r[0x200:0x204].hex())
        positions[str(i)]={"state_index":i,"x":xx,"y":yy,"tile":r[0x201],"attr":r[0x202],"prg_offset_hex":hex(0x1d41d+2*i),"source":f"p3_cursor_visible_p1_state_{i:02d}"}
    obj={"schema_version":"1.0","source_sha256":sha256(ROM),"groups":groups,"cursor_positions":positions,"notes":["Map overlay shared across state selector and five American circuit screens; OAM and location coordinates untouched.","All 12 groups based on exact PRG loader traces, actual VRAM, and physical CHR usage. Reserve slots only within dedicated banks, no fonts or titles.","Map custom image may replace decorative route line; interactive marker positions remain original."]}
    layout=ROOT/"workspace/map_layout.json";cfg=ROOT/"data/map_screen.json"
    if cfg.exists() and layout.exists() and json.loads(cfg.read_text())!=json.loads(layout.read_text()):
        if obj!=json.loads(layout.read_text()):raise ValueError("Map layout changed; user config preserved")
        return
    dump_json(layout,obj);dump_json(cfg,obj)
    for g in groups:print(g["id"],len(g["safe_tiles"]),"slots",sum(t["reserve"] for t in g["safe_tiles"]),"reserve",len(g["contexts"]),"contexts",g["palette_records"])
if __name__=="__main__":main()
