"""Generate Gate 2 immutable layout using the proven exact ROM and phase 2 traces."""
from common import *
from stage_codec import decode_stream,chunks_from_packets
from stage_assets import *
import csv,re,collections,copy
ROM=SOURCE.read_bytes(); H=validate_source(ROM);P=ROM[16:131088];CHR=ROM[131088:]
NAMES=["DAYTONA","NEW YORK","CHICAGO","LAS VEGAS","LOS ANGELES","HAWAII","US NAVY","USSR","EXERCISE"]
GROUPS=[[0],[1],[2],[3],[4],[5,6,7,8,9],[10],[11],[12]]
IDS=["daytona","new_york","chicago","las_vegas","los_angeles","hawaii","us_navy","ussr","exercise"]
VIEWS=["center","view1","view2","view3","view4"]
def vram(i,view="center"):return (ROOT/f"workspace/traces/p2_stage_{i}_{view}_vram.bin").read_bytes()
def csv_rows(path):
    with Path(path).open(newline="") as f:
        yield from csv.DictReader(f)
def trace_rows(tag):return csv_rows(ROOT/f"workspace/traces/{tag}_ppu.csv")
def bank_fingerprints(row):
    return [next(i for i in range(16) if P[i*8192:i*8192+32].hex()==row[k]) for k in ["bank8","bankA","bankC","bankE"]]
def maps(i):
    tag=f"p2_stage_{i}";rs=list(csv_rows(ROOT/f"workspace/traces/{tag}_streams.csv"))
    rows=rs[-(2 if i==12 else 6):];other=rs[:-(2 if i==12 else 6)]
    expected=[0x2000,0x2400] if i==12 else [0x2000,0x21c0,0x23c0,0x2400,0x25c0,0x27c0]
    assert [int(r["dest"],16) for r in rows]==expected
    chunks=[];nt=bytearray(2048);actual=bytearray()
    for r in rows:
        dest=int(r["dest"],16);plain,packets=decode_stream(P,int(r["ptr"],16),bank_fingerprints(r),dest)
        actual.extend(plain);nt[dest-0x2000:dest-0x2000+len(plain)]=plain
        chunks.extend(chunks_from_packets(packets))
    lo=min(int(r["frame"]) for r in rows);hi=max(int(r["frame"]) for r in rows)+1
    writes=bytes(int(r["value"],16) for r in trace_rows(tag) if lo<=int(r["frame"])<=hi and r["reg"]=="2007" and r["pc"] in ("847B","848C","84A5","84C6"))
    assert actual==writes,(i,len(actual),len(writes))
    assert nt==vram(i)[0x2000:0x2800],i
    others=set()
    for r in other:
        _,pk=decode_stream(P,int(r["ptr"],16),bank_fingerprints(r),int(r["dest"],16))
        for x in pk:others.update(range(x.prg,x.prg+len(x.raw)))
    return chunks,bytes(nt),others,len(writes)
def mmc3(i):
    tag=f"p2_stage_{i}";frames={int(x[1]):x[0] for x in re.findall(r"(center|view\d) frame=(\d+)",(ROOT/f"workspace/traces/{tag}_smoke.txt").read_text())}
    reg={};sel=ctrl=0;history=collections.defaultdict(set);snap={}; scroll=collections.defaultdict(list)
    for r in trace_rows(tag):
        fr=int(r["frame"]);val=int(r["value"],16)
        if r["reg"]=="8000":sel=val
        elif r["reg"]=="8001":reg[sel&7]=val
        elif r["reg"]=="2000":ctrl=val
        if fr>=min(frames):
            for slot in range(6):
                if slot in reg:history[slot].add(reg[slot])
        if fr in frames:
            if r["reg"]=="2005":scroll[fr].append(val)
            snap[fr]=(sel,ctrl,reg.copy())
    result=[]
    for fr,view in frames.items():
        sel,ctrl,reg=snap[fr]
        assert sel&128 and not ctrl&16
        banks=[reg[k] for k in range(2,6)]
        v=vram(i,view)
        assert all(v[j*1024:(j+1)*1024]==CHR[b*1024:(b+1)*1024] for j,b in enumerate(banks))
        result.append({"view":view,"frame":fr,"scroll_x":scroll[fr][-2],"background_banks":banks})
    assert len({tuple(x["background_banks"]) for x in result})==1
    return result,{str(k):sorted(v) for k,v in history.items()}
def menu_names():
    names={}
    # Canonical small font table record.
    for i in range(6):
        off=0x1d5b8+i*12;row=P[off:off+12]
        plain=bytes(63 if c==" " else ord(c)-65 for c in NAMES[i].ljust(11))
        assert row==plain+b"\xff"
        v=(ROOT/f"workspace/traces/p2_vs_names_s{i}_vram.bin").read_bytes()
        assert v[0x2000+9*32+18:0x2000+9*32+29]==plain
        names[i]=[{"context":"stage_select","storage_type":"prg_text","prg_offset_hex":hex(off),"max_bytes":11,"original_hex":plain.hex(),"proof_trace":f"p2_vs_names_s{i}","encoding":"A=00..Z=19, SPACE=3F"}]
    # Default DAYTONA embedded in the configuration nametable (actual selected RLE stream b132).
    assert P[0x7156:0x715d]==bytes(ord(c)-65 for c in "DAYTONA")
    names[0].append({"context":"configuration_initial","storage_type":"prg_text","prg_offset_hex":"0x7156","max_bytes":7,"original_hex":P[0x7156:0x715d].hex(),"proof_trace":"p2_vs_names_streams.csv: frame 520, ptr b132"})
    # The original American map labels use a narrow two-row font. Match raw literal packets directly.
    glyph={}
    # Explicit per-letter tile widths from five on-screen verified labels.
    specs=[list("DAYTONA"),["N","E","W"," ","Y","O","R","K"],list("CHICAGO"),["L","A","S","  ","V","E","G","A","S"],["L","O","S","  ","A","N","G","E","L","E","S"]]
    for i in range(5):
        v=vram(i,"intro");rr=[]
        for y in [23,24]:
            r=v[0x2000+y*32:0x2000+(y+1)*32];a=next(j for j,x in enumerate(r) if x!=255);b=32-next(j for j,x in enumerate(r[::-1]) if x!=255)
            plain=r[a:b];hits=[j for j in range(len(P)) if P.startswith(plain,j)];assert len(hits)==1
            off=hits[0];assert P[off-1]==0x40+len(plain)
            rr.append({"prg_offset_hex":hex(off),"original_hex":plain.hex(),"ppu_offset_hex":hex(0x2000+y*32+a)})
        width=len(bytes.fromhex(rr[0]["original_hex"]));at=0
        for ch in specs[i]:
            n=2 if ch in ("W","  ") else 1
            if ch!="  ":glyph.setdefault(ch,[bytes.fromhex(r["original_hex"])[at:at+n].hex() for r in rr])
            at+=n
        assert at==width
        names[i].append({"context":"map_label","storage_type":"chr_tiles","prg_offset_hex":rr[0]["prg_offset_hex"],"max_bytes":width,"max_tile_columns":width,"rows":rr,"proof_trace":f"p2_stage_{i}_intro"})
    return names,glyph
def main():
    names,glyph=menu_names()
    raw=[maps(i) for i in range(13)]; banks=[mmc3(i) for i in range(13)]
    metadata=[];all_other=set().union(*(x[2] for x in raw))
    # Stage stream uniqueness by byte interval across distinct decor groups.
    use=collections.defaultdict(set)
    for j,inds in enumerate(GROUPS):
        for c in raw[inds[0]][0]:
            off=int(c["prg_offset_hex"],16)
            for a in range(off,off+len(bytes.fromhex(c["encoded_hex"]))):use[a].add(j)
    for j,inds in enumerate(GROUPS):
        i=inds[0];chunks,nt,_,written=raw[i]
        assert all(raw[k][1]==nt for k in inds)
        v=vram(i);pal=v[0x3f00:0x3f10];bg=banks[i][0][0]["background_banks"]
        palvariants={vram(k,view)[0x3f00:0x3f10] for k in inds for view in VIEWS}
        actual_palettes=collections.defaultdict(list)
        for k in inds:
            start=min(int(r["frame"]) for r in list(csv_rows(ROOT/f"workspace/traces/p2_stage_{k}_streams.csv"))[-(2 if k==12 else 6):])
            for r in trace_rows(f"p2_stage_{k}"):
                if int(r["frame"])>=start and r["reg"]=="2007" and r["pc"]=="ED6F":actual_palettes[k,int(r["frame"])].append(int(r["value"],16))
        assert all(len(p)==16 for p in actual_palettes.values())
        assert palvariants<={bytes(p) for p in actual_palettes.values()}
        palvariants.update(bytes(p) for p in actual_palettes.values())
        palrecords=[]
        for pa in sorted(palvariants):
            hits=[a for a in range(len(P)) if P.startswith(pa,a)];assert len(hits)==1
            palrecords.append({"prg_offset_hex":hex(hits[0]),"hex":pa.hex(),"proof_write_frames":[[k,f] for (k,f),p in actual_palettes.items() if bytes(p)==pa]})
        poff=next(int(x["prg_offset_hex"],16) for x in palrecords if x["hex"]==pal.hex())
        for c in chunks:
            off=int(c["prg_offset_hex"],16);n=len(bytes.fromhex(c["encoded_hex"]))
            c["exclusive"] = all(use[o]=={j} and o not in all_other for o in range(off,off+n))
        owned={}
        for k,c in enumerate(chunks):
            dest=int(c["ppu_offset_hex"],16)-0x2000
            for a in range(dest,dest+len(bytes.fromhex(c["decoded_hex"]))):owned[a]=k
        safe=set();blocked=set();protected_colors=set();tile_pals=collections.defaultdict(set);observed_writes=set()
        for k in inds:
            for view in VIEWS:
                w=vram(k,view);n=w[0x2000:0x2800]
                for y in range(30):
                    for x in range(64):
                        a=tile_addr(x,y);t=n[a];q=pal_index(n,x,y)
                        editable=not protected(x,y)
                        if editable:safe.add(t);tile_pals[t].add(q)
                        else:
                            blocked.add(t)
                            if x<49:protected_colors.update(q*4+c for c in set(decode_tile(w[t*16:t*16+16])))
        # Verify real VS match renders the same venue, not merely a selection label.
        if j<6:
            z=(ROOT/f"workspace/traces/p2_vs_match_{j}_match_vram.bin").read_bytes()
            r=(ROOT/f"workspace/traces/p2_vs_match_{j}_match_ram.bin").read_bytes()
            assert r[0x54]==j and z[:4096]==v[:4096] and z[0x2000:0x2800]==nt and z[0x3f00:0x3f10] in palvariants
        # The first two banks are unique to each normal venue; exercise owns all four.
        safe_tiles=sorted(t for t in safe-blocked if (t//64)<(4 if i==12 else 2))
        # Unused slots: only first two dedicated banks, no use in any captured
        # tilemap nor ANY PPUDATA write since match load (conservative).
        for k in inds:
            start=min(int(r["frame"]) for r in list(csv_rows(ROOT/f"workspace/traces/p2_stage_{k}_streams.csv"))[-(2 if k==12 else 6):])
            for r in trace_rows(f"p2_stage_{k}"):
                if int(r["frame"])>=start and r["reg"]=="2007":observed_writes.add(int(r["value"],16))
        reserve=sorted(set(range(128))-(safe|blocked|observed_writes))
        slots=[{"tile_id":t,"chr_file_offset_hex":hex(H["chr_file_offset"]+bg[t//64]*1024+(t%64)*16),"palette_index":min(tile_pals[t]) if t in safe_tiles else 0,"palettes_used":sorted(tile_pals[t]),"reserve":t in reserve} for t in safe_tiles+reserve]
        palette_safe=[x for x in range(16) if x%4 and x not in protected_colors] if len(palvariants)==1 else []
        editable_cells=[]
        for y in range(30):
            for x in range(64):
                a=tile_addr(x,y)
                if not protected(x,y) and a in owned and chunks[owned[a]]["exclusive"]:editable_cells.append([x,y])
        # Editable attribute quadrants require all four tiles to be inside mask.
        editable_set={tuple(c) for c in editable_cells};attrs=[]
        for y in range(0,30,2):
            for x in range(0,64,2):
                a=attr_addr(x,y)
                if all((x+dx,y+dy) in editable_set for dx in range(2) for dy in range(2)) and a in owned and chunks[owned[a]]["exclusive"]:attrs.append([x,y])
        ident=IDS[j];assets=ROOT/"assets/stages";assets.mkdir(exist_ok=True)
        reference=stage_image(nt,v[:4096],pal);reference.save(assets/f"{ident}_ref.png")
        # Sheet contains only slots safe to edit, colorized by observed palette.
        rgb=colors();sheet=Image.new("RGB",(128,128));mask=Image.new("L",(512,240));template=Image.new("RGBA",(512,240))
        for slot in slots:
            t=slot["tile_id"];q=slot["palette_index"];im=Image.new("RGB",(8,8));im.putdata([rgb[pal[q*4+k]] for k in decode_tile(v[t*16:t*16+16])]);sheet.paste(im,(t%16*8,t//16*8))
        for x,y in editable_cells:
            mask.paste(255,(x*8,y*8,x*8+8,y*8+8))
        # Transparent template intentionally does not reproduce any game's artwork.
        template.save(assets/f"{ident}_template.png");mask.save(assets/f"{ident}_editable_mask.png")
        sheet.save(assets/f"{ident}_chr.png")
        name={"original":NAMES[j],"new":NAMES[j],"occurrences":names.get(j,[]),"editable":j<6}
        if j==5:name["occurrences"].append({"context":"world_intro_banner","storage_type":"chr_tiles","chr_bank":46,"tiles_top":list(range(0xa4,0xad)),"tiles_bottom":list(range(0xb4,0xbd)),"max_bytes":11,"proof":"p2_stage_5..9 intro: unique title glyph slots in bank 46","note":"Original user replacement text rendered in a distinct compact 5×7 font."})
        if j>=6:name["note"]="Aucun nom de lieu indépendant affiché; label de l'adversaire (phase 1) ou mode Exercise. Nom descriptif uniquement."
        metadata.append({"id":ident,"stage_indices":inds,"mode_availability":["vs","american_circuit"] if j<5 else ["vs","world_cup"] if j==5 else ["world_cup"] if j<8 else ["exercise"],"name":name,"chr_banks":{"background_1k_banks":bg,"animated_1k_banks":[],"sprite_2k_register_history":{str(k):sorted(set().union(*(set(banks[s][1][str(k)]) for s in inds))) for k in (0,1)},"hud_split_scanline":None,"status":"Background mapping constant in captured gameplay; animated sprites separately banked."},"palettes":{"prg_offset_hex":hex(poff),"original_16_bytes_hex":[f"{p:02x}" for p in pal],"new_16_bytes_hex":[f"{p:02x}" for p in pal],"variants":palrecords,"editable_indices":palette_safe,"dynamic":len(palvariants)>1},"nametable":{"encoding":"rle_chained","prg_offset_hex":chunks[0]["prg_offset_hex"],"compressed_size_bytes":sum(len(bytes.fromhex(c["encoded_hex"]))+3 for c in chunks),"decoded_hex":nt.hex(),"streams":chunks,"visible_width_px":392,"height_px":240,"ppu_bytes_exactly_verified":written,"protected_gameplay_rect_px":{"court_lines":{"x":0,"y":112,"w":392,"h":128},"net":{"x":152,"y":16,"w":96,"h":224},"side_edges":{"x":0,"y":96,"w":40,"h":16}},"editable_cells":editable_cells,"editable_attribute_quadrants":attrs},"safe_chr_tiles":slots,"edit_mode":"none","reference_png":f"assets/stages/{ident}_ref.png","chr_sheet_png":f"assets/stages/{ident}_chr.png","template_png":f"assets/stages/{ident}_template.png","editable_mask_png":f"assets/stages/{ident}_editable_mask.png","custom_asset_png":None,"tile_sheet_png":None,"proof_views":{str(k):banks[k][0] for k in inds},"vs_match_verified":j<6})
    # Header graphics used only once per intro row, physical font bank 46.
    for i in range(5,10):
        v=vram(i,"intro");assert v[2048:3072]==CHR[46*1024:47*1024]
        for t in list(range(0xa4,0xad))+list(range(0xb4,0xbd)):assert v[0x2000:0x23c0].count(t)==1
    # Bank 31 is specific to the American circuit map in observed traces; its unused
    # BG tile indices can host a distinct original compact replacement font.
    used=set()
    for i in range(5):
        v=vram(i,"intro");assert v[3072:4096]==CHR[31*1024:32*1024]
        used.update(v[0x2000:0x23c0]);used.update(v[0x2400:0x27c0])
        tag=f"p2_stage_{i}";r=list(csv_rows(ROOT/f"workspace/traces/{tag}_streams.csv"))
        frame=int(re.search(r"intro frame=(\d+)",(ROOT/f"workspace/traces/{tag}_smoke.txt").read_text())[1])
        lo=max(int(x["frame"]) for x in r if int(x["frame"])<frame);hi=min(int(x["frame"]) for x in r if int(x["frame"])>frame)
        for x in trace_rows(tag):
            if lo<=int(x["frame"])<hi and x["reg"]=="2007" and 0x2000<=int(x["ppu_candidate"])<0x23c0:used.add(int(x["value"],16))
    city_free=sorted(set(range(192,256))-used)
    obj={"schema_version":"1.0","source_sha256":sha256(ROM),"city_font_extension":{"chr_bank":31,"unused_tiles":city_free,"proof":"five American map VRAM/PPU traces; bank 31 absent from state-select (bank 112 instead) and gameplay BG banks"},"stages":metadata,"stage_index_map":{str(i):IDS[j] for j,g in enumerate(GROUPS) for i in g},"city_font":glyph,"notes":["13 sélections, 9 décors distincts.","L'aire de jeu, les bords et le HUD sont protégés. Éditer les couleurs globales uniquement aux indices vérifiés n'affectant pas ces pixels.","Les changements de palettes dynamiques de Las Vegas sont documentés mais non éditables en mode sûr.","Les graphismes de titres/enseignes ne sont pas des noms PRG; le titre Hawaii possède une fenêtre CHR dédiée."]}
    layout=ROOT/"workspace/stage_layout.json";cfg=ROOT/"data/stages.json"
    if cfg.exists() and layout.exists() and json.loads(cfg.read_text())!=json.loads(layout.read_text()):
        if obj!=json.loads(layout.read_text()):raise ValueError("Inventaire changé avec configuration utilisateur modifiée")
        print("Configuration utilisateur conservée");return
    dump_json(layout,obj);dump_json(cfg,obj)
    for s in metadata:print(s["id"],s["stage_indices"],len(s["safe_chr_tiles"]),"tiles",len(s["nametable"]["editable_cells"]),"cells","palette",s["palettes"]["editable_indices"])
if __name__=="__main__":main()
