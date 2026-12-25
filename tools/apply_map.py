"""Constrained editor of map, portraits and intro illustrations (same-size PRG, CHR only)."""
from common import *
from stage_assets import colors,nearest_tile
from stage_codec import decode_stream,chunks_from_packets,encode_chunk
from inventory_maps import physical,attr,inside,render
from PIL import Image,ImageOps
import copy

def asset(path):
    p=(ROOT/path).resolve()
    if not p.is_relative_to(ROOT) or not p.is_file():raise ValueError("Image locale invalide")
    return p
def load_current(rom,c):
    """Decode current streams, preserving dynamic VRAM cells where loader and snapshot differ."""
    prg=rom[16:131088];nt=bytearray.fromhex(c["nametable_hex"]);owners={};chunks=[]
    for r in c["roots"]:
        plain,pk=decode_stream(prg,r["ptr"],r["prg_banks"],r["dest"])
        pts=chunks_from_packets(pk);orig=r["chunks"]
        if len(pts)!=len(orig):raise ValueError("Chaînage modifié")
        for a,b in zip(pts,orig):
            for key in ("prg_offset_hex","ppu_offset_hex","chain_hex"):
                if a[key]!=b[key]:raise ValueError("Ancre RLE modifiée")
            if len(a["encoded_hex"])!=len(b["encoded_hex"]) or len(a["decoded_hex"])!=len(b["decoded_hex"]):raise ValueError("Longueur RLE modifiée")
        for p,original_chunk in zip(pts,orig):
            o=int(p["ppu_offset_hex"],16)-c["page"];current=bytes.fromhex(p["decoded_hex"]);prior=bytes.fromhex(original_chunk["decoded_hex"])
            # Only overlay changed bytes; original snapshot includes later dynamic labels.
            k=len(chunks);chunks.append(p)
            for j,b in enumerate(current):
                pos=o+j
                if 0<=pos<1024:
                    owners[pos]=(k,j)
                    if b!=prior[j]:nt[pos]=b
                    elif pos>=960:nt[pos]=b
    return nt,chunks,owners

def preview(rom,ctx):
    nt,_,_=load_current(rom,ctx);off=16+int(ctx["palette_prg_offset_hex"],16)
    return render(nt,ctx["banks"],rom[off:off+16],rom)

def changed_runs(start,old,new):
    i=0
    while i<len(old):
        if old[i]==new[i]:i+=1;continue
        j=i+1
        while j<len(old) and old[j]!=new[j]:j+=1
        yield start+i,old[i:j],new[i:j];i=j

def apply(original,base,config_path):
    h=validate_source(original);cfg=json.loads(Path(config_path).read_text());layout=json.loads((ROOT/"workspace/map_layout.json").read_text())
    if sha256(original)!=layout["source_sha256"] or cfg["source_sha256"]!=layout["source_sha256"]:raise ValueError("SHA ROM incompatible")
    check=copy.deepcopy(cfg)
    for g in check["groups"]:
        g["edit_mode"]="none";g["custom_asset_png"]=None;g["tile_sheet_png"]=None
        for p in g["palette_records"]:p["new_hex"]=p["original_hex"]
    if check!=layout:raise ValueError("Métadonnées de carte non éditables")
    out=bytearray(base);rules=[];rgb=colors()
    def write(off,old,new,cat,src,allow_base=False):
        if len(old)!=len(new) or out[off:off+len(old)]!=old:raise ValueError(f"Conflit d'écriture {src}")
        if not allow_base and original[off:off+len(old)]!=old:raise ValueError(f"Ressource déjà modifiée : {src}")
        for a,b,c in changed_runs(off,old,new):
            out[a:a+len(c)]=c;rules.append({"start":a,"end":a+len(c),"category":cat,"source_rule":src})
    for g,u in zip(layout["groups"],cfg["groups"]):
        gid=g["id"];mode=u["edit_mode"];png=u["custom_asset_png"];sheet=u["tile_sheet_png"]
        if mode not in ("none","tile_swap","full_nametable"):raise ValueError("Mode graphique inconnu")
        for p,up in zip(g["palette_records"],u["palette_records"]):
            old=bytes.fromhex(p["original_hex"]);new=bytes.fromhex(up["new_hex"])
            if len(new)!=16 or any(x>63 for x in new):raise ValueError("Palette NES invalide")
            if any(a!=b and i not in p["editable_indices"] for i,(a,b) in enumerate(zip(old,new))):raise ValueError(f"{gid}: couleur partagée protégée")
            if old!=new:write(16+int(p["prg_offset_hex"],16),old,new,"map_palette",gid)
        if mode=="none":
            if png or sheet:raise ValueError("Image fournie sans mode")
            continue
        if bool(png)==bool(sheet):raise ValueError("Fournir exactement un PNG")
        slots={s["tile_id"]:s for s in g["safe_tiles"]};c0=g["contexts"][0]
        tiles={t:bytes(out[int(s["chr_file_offset_hex"],16):int(s["chr_file_offset_hex"],16)+16]) for t,s in slots.items()}
        # Original, stable snapshots for all screen variants, current changed PRG anchors.
        states=[]
        for c in g["contexts"]:
            n,ch,own=load_current(bytes(out),c);off=16+int(c["palette_prg_offset_hex"],16)
            states.append((c,n,ch,own,bytes(out[off:off+16])))
        edits={}
        if sheet:
            if mode!="tile_swap":raise ValueError("Planche requiert tile_swap")
            im=Image.open(asset(sheet)).convert("RGB");ref=Image.open(ROOT/g["sheet_png"]).convert("RGB")
            if im.size!=(128,128):raise ValueError("Planche 128x128 obligatoire")
            pal=states[0][4]
            for t in range(256):
                box=(t%16*8,t//16*8,t%16*8+8,t//16*8+8);b=im.crop(box)
                if b.tobytes()==ref.crop(box).tobytes():continue
                if t not in slots:raise ValueError(f"Tuile {t:02X} non exclusive")
                q=min(slots[t]["palettes_used"],default=0);edits[t]=nearest_tile(b,pal[q*4:q*4+4])
        else:
            im=Image.open(asset(png)).convert("RGBA")
            if im.size!=(256,240):raise ValueError("Carte/portrait : PNG 256x240 requis")
            cells={};rect=g["rect_tiles"]
            for y in range(30):
                for x in range(32):
                    b=im.crop((x*8,y*8,x*8+8,y*8+8));alpha=b.getchannel("A").getextrema()
                    if alpha==(0,0):continue
                    if alpha!=(255,255) or not inside(rect,x,y):raise ValueError(f"{gid}: tuile ({x},{y}) protégée ou semi-transparente")
                    cells[x,y]=b
            if not cells:raise ValueError("Image sans contenu éditable")
            wanted=[];untouched=set()
            for c,n,ch,own,pal in states:
                old=bytes(n)
                if mode=="full_nametable":
                    for x,y in c["quadrants"]:
                        coords=[(x+dx,y+dy) for dx in range(2) for dy in range(2)]
                        if not all(k in cells for k in coords):continue
                        pixels=[p[:3] for k in coords for p in cells[k].getdata()]
                        def err(q):
                            cl=[rgb[z] for z in pal[q*4:q*4+4]]
                            return sum(min(sum((a-b)**2 for a,b in zip(px,p)) for p in cl) for px in pixels)
                        prev=attr(n,x,y);q=min(range(4),key=lambda q:(err(q),q!=prev))
                        a=960+(y//4)*8+x//4;shift=(y%4//2)*4+(x%4//2)*2;n[a]=(n[a]&~(3<<shift))|(q<<shift)
                desired={k:nearest_tile(b,pal[attr(n,*k)*4:attr(n,*k)*4+4]) for k,b in cells.items()}
                untouched.update(n[y*32+x] for y in range(30) for x in range(32) if (x,y) not in cells)
                wanted.append((c,n,ch,own,pal,old,desired))
            if mode=="tile_swap":
                for c,n,ch,own,pal,old,desired in wanted:
                    for k,p in desired.items():
                        t=n[k[1]*32+k[0]]
                        if t not in slots:
                            off=physical(c["banks"],t)
                            if p!=out[off:off+16]:raise ValueError(f"{gid}: tuile protégée {t:02X}")
                            continue
                        if t in edits and edits[t]!=p:raise ValueError("Même tuile, motifs incompatibles; utiliser full_nametable")
                        edits[t]=p
                for t in list(edits):
                    if edits[t]==tiles[t]:del edits[t]
                    elif t in untouched:raise ValueError(f"Tuile {t:02X} réutilisée hors du dessin; choisir planche ou full_nametable")
            else:
                free=set(slots)-untouched;assigned={};patterns={p for *_,desired in wanted for p in desired.values()}
                # Pick exact existing motifs first; reuse all free slots without touching occupied others.
                for p in sorted(patterns):
                    cand=[t for t,b in tiles.items() if b==p]
                    if cand:
                        t=min(cand,key=lambda t:(t in free,t));free.discard(t);assigned[p]=t
                for p in sorted(patterns-set(assigned)):
                    if not free:raise ValueError(f"{gid}: budget CHR dépassé ({len(patterns)} motifs uniques, {len(slots)} slots; tous ne sont pas libres)")
                    t=min(free);free.remove(t);assigned[p]=t;edits[t]=p
                pending={}
                for c,n,ch,own,pal,old,desired in wanted:
                    for (x,y),p in desired.items():
                        pos=y*32+x;t=n[pos]
                        # Canonicalize equal patterns, even when the original used
                        # duplicate physical indices, to reduce RLE entropy.
                        n[pos]=assigned[p]
                    changes={}
                    for pos,(a,b) in enumerate(zip(old,n)):
                        if a==b:continue
                        if pos not in own:raise ValueError("Cellule sans origine PRG")
                        k,j=own[pos];chunk=ch[k]
                        if k not in changes:changes[k]=bytearray.fromhex(chunk["decoded_hex"])
                        changes[k][j]=b
                    for k,v in changes.items():
                        chunk=ch[k];oldraw=bytes.fromhex(chunk["encoded_hex"])
                        try:new=encode_chunk(chunk,bytes(v))
                        except (ValueError,RecursionError) as e:raise ValueError(f"{gid}: budget RLE dépassé à {chunk['prg_offset_hex']}") from e
                        off=16+int(chunk["prg_offset_hex"],16)
                        if off in pending and pending[off]!=(oldraw,new):raise ValueError("Conflit entre variantes partagées de l'écran")
                        pending[off]=(oldraw,new)
                for off,(oldraw,new) in pending.items():write(off,oldraw,new,"map_nametable",gid,allow_base=True)
                for c,n,*_ in wanted:
                    actual,_,_=load_current(bytes(out),c)
                    if actual!=n:raise ValueError(f"{gid}: décompression après édition différente de la cible")
        for t,p in edits.items():
            off=int(slots[t]["chr_file_offset_hex"],16);write(off,tiles[t],p,"map_chr",gid+f":tile_{t:02x}")
    return bytes(out),rules

def merge_rules(prior,later):
    """Logical RLE replacement can re-encode a chunk containing an earlier renamed label.
    Earlier output is protected by the screen decoder's full-page equality check.
    CHR and other physical overlaps remain forbidden."""
    out=list(prior)
    for r in later:
        next_rules=[]
        for p in out:
            if max(r["start"],p["start"])>=min(r["end"],p["end"]):next_rules.append(p);continue
            if r["category"]!="map_nametable" or p["category"] not in ("team_text","stage_name"):raise ValueError("Conflit de ressources graphiques")
            if p["start"]<r["start"]:next_rules.append({**p,"end":r["start"]})
            if p["end"]>r["end"]:next_rules.append({**p,"start":r["end"]})
        out=next_rules+[r]
    return out
