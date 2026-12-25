"""Gate 2 edits: exact-size verified names, palette slots, CHR tiles and constrained RLE layout."""
from common import *
from stage_assets import *
from stage_codec import encode_chunk,decode_stream
import copy
# Original generic 5x7 replacement label font (not copied from the game).
FONT5={
"A":[14,17,17,31,17,17,17],"B":[30,17,17,30,17,17,30],"C":[14,17,16,16,16,17,14],
"D":[30,17,17,17,17,17,30],"E":[31,16,16,30,16,16,31],"F":[31,16,16,30,16,16,16],
"G":[14,17,16,23,17,17,15],"H":[17,17,17,31,17,17,17],"I":[14,4,4,4,4,4,14],
"J":[7,2,2,2,2,18,12],"K":[17,18,20,24,20,18,17],"L":[16,16,16,16,16,16,31],
"M":[17,27,21,21,17,17,17],"N":[17,25,21,19,17,17,17],"O":[14,17,17,17,17,17,14],
"P":[30,17,17,30,16,16,16],"Q":[14,17,17,17,21,18,13],"R":[30,17,17,30,20,18,17],
"S":[15,16,16,14,1,1,30],"T":[31,4,4,4,4,4,4],"U":[17,17,17,17,17,17,14],
"V":[17,17,17,17,17,10,4],"W":[17,17,17,21,21,21,10],"X":[17,17,10,4,10,17,17],
"Y":[17,17,10,4,4,4,4],"Z":[31,1,2,4,8,16,31]," ":[0]*7}
def label_tiles(name):
    im=Image.new("L",(72,16));scale=2 if len(name)<=6 else 1
    ox=(72-(6*len(name)-1)*scale)//2
    for j,c in enumerate(name):
        for y,row in enumerate(FONT5[c]):
            for x in range(5):
                if row&(16>>x): im.paste(1,(ox+(j*6+x)*scale,1+y*2,ox+(j*6+x+1)*scale,3+y*2))
    return [encode_tile(list(im.crop((x*8,y*8,x*8+8,y*8+8)).getdata())) for y in range(2) for x in range(9)]
def resolve_asset(s):
    p=(ROOT/s).resolve()
    if not p.is_relative_to(ROOT) or not p.is_file():raise ValueError("Image doit être un fichier dans le projet")
    return p
def apply(original,base,config_path):
    h=validate_source(original);cfg=json.loads(Path(config_path).read_text())
    layout=json.loads((ROOT/"workspace/stage_layout.json").read_text())
    if sha256(original)!=layout["source_sha256"] or cfg["source_sha256"]!=layout["source_sha256"]:raise ValueError("ROM SHA-256 incompatible")
    # Only explicit user fields may vary.
    check=copy.deepcopy(cfg)
    for s in check["stages"]:
        s["name"]["new"]=s["name"]["original"]
        s["palettes"]["new_16_bytes_hex"]=s["palettes"]["original_16_bytes_hex"]
        s["edit_mode"]="none";s["custom_asset_png"]=None;s["tile_sheet_png"]=None
    if check!=layout:raise ValueError("Métadonnées modifiées; seuls nom, palette, mode et fichiers PNG sont éditables")
    out=bytearray(base);rules=[]
    def write(off,old,new,cat,source):
        if len(old)!=len(new) or original[off:off+len(old)]!=old or out[off:off+len(old)]!=old:raise ValueError(f"Ancre invalide, conflit ou longueur différente: {source}")
        if new==old:return
        out[off:off+len(old)]=new;rules.append({"start":off,"end":off+len(old),"category":cat,"source_rule":source})
    def wprg(off,old,new,cat,source):write(16+off,old,new,cat,source)
    glyph=copy.deepcopy(layout["city_font"])
    # Allocate only the new characters actually requested in the proven free
    # American map font slots, never altering original glyph tiles.
    city_bank=layout["city_font_extension"]["chr_bank"]
    free=iter(layout["city_font_extension"]["unused_tiles"]); allocated={}
    requested=set()
    for s,u in zip(layout["stages"],cfg["stages"]):
        if s["name"]["original"]!=u["name"]["new"] and any(o["context"]=="map_label" for o in s["name"]["occurrences"]):
            requested.update(u["name"]["new"])
    for ch in sorted(requested-set(glyph)):
        if ch not in FONT5:raise ValueError("Caractère non pris en charge")
        im=Image.new("L",(8,16))
        for y,row in enumerate(FONT5[ch]):
            for x in range(5):
                if row&(16>>x):im.paste(1,(x+1,1+y*2,x+2,3+y*2))
        values=[]
        for y in range(2):
            pattern=encode_tile(list(im.crop((0,y*8,8,y*8+8)).getdata()))
            if pattern not in allocated:
                try:t=next(free)
                except StopIteration:raise ValueError("Budget des glyphes supplémentaires de la carte dépassé")
                allocated[pattern]=t
                off=h["chr_file_offset"]+city_bank*1024+(t%64)*16
                write(off,original[off:off+16],pattern,"stage_name",f"city_font:{ch}")
            values.append(f"{allocated[pattern]:02x}")
        glyph[ch]=values
    for s,u in zip(layout["stages"],cfg["stages"]):
        id=s["id"];name=u["name"]["new"];orig_name=s["name"]["original"]
        if name!=orig_name:
            if not s["name"]["editable"]:raise ValueError(f"{id}: aucun nom de lieu indépendant; utiliser équipes/mode")
            if not isinstance(name,str) or not name.strip() or any(c not in FONT5 for c in name) or len(name)>11:raise ValueError(f"{id}: nom A-Z et espace, 11 caractères maximum")
            for o in s["name"]["occurrences"]:
                if o["context"]=="map_label":
                    if any(c not in glyph for c in name):raise ValueError(f"{id}: alphabet carte = {''.join(glyph)}")
                    for row_index,r in enumerate(o["rows"]):
                        encoded=b"".join(bytes.fromhex(glyph[c][row_index]) for c in name)
                        n=o["max_tile_columns"]
                        if len(encoded)>n:raise ValueError(f"{id}: nom dépasse {n} colonnes")
                        # Center within original fixed span; preserve literal header.
                        pad=n-len(encoded);new=b"\xff"*(pad//2)+encoded+b"\xff"*(pad-pad//2)
                        wprg(int(r["prg_offset_hex"],16),bytes.fromhex(r["original_hex"]),new,"stage_name",id+":map_label")
                elif o["context"]=="world_intro_banner":
                    for t,new in zip(o["tiles_top"]+o["tiles_bottom"],label_tiles(name)):
                        off=h["chr_file_offset"]+o["chr_bank"]*1024+(t%64)*16
                        write(off,original[off:off+16],new,"stage_name",id+":world_intro_banner")
                else:
                    n=o["max_bytes"]
                    if len(name)>n:raise ValueError(f"{id}: {o['context']} max {n} caractères")
                    new=bytes(63 if c==" " else ord(c)-65 for c in name.ljust(n))
                    wprg(int(o["prg_offset_hex"],16),bytes.fromhex(o["original_hex"]),new,"stage_name",id+":"+o["context"])
        oldpal=bytes(int(x,16) for x in s["palettes"]["original_16_bytes_hex"])
        try:pal=bytes(int(x,16) for x in u["palettes"]["new_16_bytes_hex"])
        except Exception as e:raise ValueError(f"{id}: palette hex invalide") from e
        if len(pal)!=16 or any(c>63 for c in pal):raise ValueError(f"{id}: palette NES 16 couleurs 00..3F")
        for k,(a,b) in enumerate(zip(oldpal,pal)):
            if a!=b and k not in s["palettes"]["editable_indices"]:raise ValueError(f"{id}: couleur {k} protégée ou palette animée")
        if oldpal!=pal:wprg(int(s["palettes"]["prg_offset_hex"],16),oldpal,pal,"stage_palette",id)
        mode=u["edit_mode"];sheet=u["tile_sheet_png"];png=u["custom_asset_png"]
        if mode not in ("none","tile_swap","full_nametable"):raise ValueError("Mode inconnu")
        if mode=="none":
            if png or sheet:raise ValueError(f"{id}: choisir un mode d'édition")
            continue
        if bool(sheet)==bool(png):raise ValueError(f"{id}: fournir exactement un PNG (planche ou overlay)")
        nt=bytearray.fromhex(s["nametable"]["decoded_hex"]);oldnt=bytes(nt)
        slots={x["tile_id"]:x for x in s["safe_chr_tiles"]};banks=s["chr_banks"]["background_1k_banks"]
        patterns=[original[h["chr_file_offset"]+banks[t//64]*1024+t%64*16:h["chr_file_offset"]+banks[t//64]*1024+t%64*16+16] for t in range(256)]
        edits={}
        if sheet:
            if mode!="tile_swap":raise ValueError("Planche uniquement en tile_swap")
            im=Image.open(resolve_asset(sheet)).convert("RGB")
            if im.size!=(128,128):raise ValueError("Planche 128x128 PNG requise")
            ref=Image.open(ROOT/s["chr_sheet_png"]).convert("RGB")
            for t in range(256):
                box=(t%16*8,t//16*8,t%16*8+8,t//16*8+8);crop=im.crop(box)
                if crop.tobytes()==ref.crop(box).tobytes():continue
                if t not in slots:raise ValueError(f"{id}: tuile {t:02X} protégée")
                q=slots[t]["palette_index"];edits[t]=nearest_tile(crop,pal[q*4:q*4+4])
        else:
            im=read_overlay(resolve_asset(png));safe={tuple(x) for x in s["nametable"]["editable_cells"]};cells={}
            for y in range(30):
                for x in range(64):
                    crop=im.crop((x*8,y*8,x*8+8,y*8+8));al=crop.getchannel("A").getextrema()
                    if al==(0,0):continue
                    if al!=(255,255) or (x,y) not in safe:raise ValueError(f"{id}: tuile ({x},{y}) semi-transparente ou protégée")
                    cells[x,y]=crop
            if not cells:raise ValueError("PNG ne contient aucune tuile modifiable")
            if mode=="full_nametable":
                # Optimize one palette for an entire 16x16 quadrant only when all 4 tiles supplied.
                rgb=colors()
                for x,y in s["nametable"]["editable_attribute_quadrants"]:
                    coords=[(x+dx,y+dy) for dy in range(2) for dx in range(2)]
                    if not all(c in cells for c in coords):continue
                    pixels=[px[:3] for c in coords for px in cells[c].getdata()]
                    def err(q):
                        cl=[rgb[p] for p in pal[q*4:q*4+4]]
                        return sum(min(sum((a-b)**2 for a,b in zip(px,t)) for t in cl) for px in pixels)
                    prev=pal_index(nt,x,y);q=min(range(4),key=lambda q:(err(q),q!=prev))
                    a=attr_addr(x,y);shift=attr_shift(x,y);nt[a]=(nt[a]&~(3<<shift))|(q<<shift)
            desired={c:nearest_tile(crop,pal[pal_index(nt,*c)*4:pal_index(nt,*c)*4+4]) for c,crop in cells.items()}
            if mode=="tile_swap":
                # An unchanged instance must not be affected by a PNG edit.
                for c,p in desired.items():
                    t=nt[tile_addr(*c)]
                    if p==patterns[t]:continue
                    if t not in slots:raise ValueError(f"{id}: tuile {t:02X} non exclusive")
                    if t in edits and edits[t]!=p:raise ValueError(f"{id}: répétitions incompatibles pour tuile {t:02X}")
                    edits[t]=p
                for y in range(30):
                    for x in range(64):
                        t=nt[tile_addr(x,y)]
                        if t in edits and desired.get((x,y),patterns[t])!=edits[t]:raise ValueError(f"{id}: la tuile {t:02X} est également utilisée hors du dessin; utiliser planche ou full_nametable")
            else:
                untouched={nt[tile_addr(x,y)] for y in range(30) for x in range(64) if (x,y) not in cells}
                free=set(slots)-untouched;assigned={};wanted=set(desired.values())
                for p in sorted(wanted):
                    candidates=[t for t,old in enumerate(patterns) if p==old]
                    if candidates:
                        t=min(candidates,key=lambda t:(t in free,t))
                        assigned[p]=t;free.discard(t)
                for p in sorted(wanted-set(assigned)):
                    if not free:raise ValueError(f"{id}: budget de tuiles exclusives dépassé")
                    t=min(free);free.remove(t);assigned[p]=t;edits[t]=p
                for c,p in desired.items():
                    addr=tile_addr(*c);t=nt[addr]
                    if patterns[t]==p and t not in edits:continue
                    nt[addr]=assigned[p]
                chunks=s["nametable"]["streams"];owners={}
                for k,c in enumerate(chunks):
                    dst=int(c["ppu_offset_hex"],16)-0x2000
                    for a in range(dst,dst+len(bytes.fromhex(c["decoded_hex"]))):owners[a]=k
                changed={}
                for a,(b,new) in enumerate(zip(oldnt,nt)):
                    if b==new:continue
                    if a not in owners:raise ValueError(f"{id}: position sans flux PRG")
                    k=owners[a];c=chunks[k]
                    if not c["exclusive"]:raise ValueError(f"{id}: flux partagé, refus")
                    if k not in changed:changed[k]=bytearray.fromhex(c["decoded_hex"])
                    changed[k][a-(int(c["ppu_offset_hex"],16)-0x2000)]=new
                for k,p in changed.items():
                    c=chunks[k];raw=bytes.fromhex(c["encoded_hex"])
                    try:new=encode_chunk(c,bytes(p))
                    except (ValueError,RecursionError) as e:raise ValueError(f"{id}: budget RLE exact dépassé à {c['prg_offset_hex']}") from e
                    wprg(int(c["prg_offset_hex"],16),raw,new,"stage_nametable",id)
                # Execute the same verified decoder over modified ROM; check whole two-page layout.
                test=bytearray(2048);root=True
                for c in chunks:
                    if root:
                        dst=int(c["ppu_offset_hex"],16)
                        plain,_=decode_stream(out[16:131088],int(c["cpu_pointer_hex"],16),[2,3,14,15],dst)
                        test[dst-0x2000:dst-0x2000+len(plain)]=plain
                    root=bytes.fromhex(c["chain_hex"])[2]==0
                if test!=nt:raise ValueError(f"{id}: reconstruction après RLE incohérente")
        for t,p in edits.items():
            if t not in slots:raise ValueError(f"{id}: tentative de modifier une tuile protégée")
            off=int(slots[t]["chr_file_offset_hex"],16);write(off,patterns[t],p,"stage_chr",f"{id}:tile_{t:02x}")
    return bytes(out),rules
