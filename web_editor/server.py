#!/usr/bin/env python3
"""Local-only web editor. Uses the tested Python pipeline; never uploads a ROM to the Internet."""
from pathlib import Path
import base64,copy,hashlib,io,json,sys,tempfile,os,subprocess,shutil
from flask import Flask,request,jsonify,send_file,send_from_directory
from PIL import Image,ImageOps,ImageChops
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/"tools"))
from common import SOURCE,validate_source,sha256,dump_json,decode_tile,encode_tile
from apply_teams import apply as apply_teams
from apply_stages import apply as apply_stages
from apply_map import apply as apply_map,merge_rules,preview as screen_preview
from apply_chr import apply_chr
from apply_prg import apply_prg
from patch_gen import diff,ips,apply_ips
from stage_assets import stage_image,colors
from stage_codec import decode_stream
from panorama_fit import panorama,fit_target,region_mask,get_profile
app=Flask(__name__,static_folder=None)
app.config["MAX_CONTENT_LENGTH"]=32*1024*1024
ORIGINAL=SOURCE.read_bytes()
HEADER=validate_source(ORIGINAL)
SHA=sha256(ORIGINAL)
TEAM=json.loads((ROOT/"workspace/team_layout.json").read_text())
STAGE=json.loads((ROOT/"workspace/stage_layout.json").read_text())
MAP=json.loads((ROOT/"workspace/map_layout.json").read_text())
assert SHA==TEAM["source_sha256"]==STAGE["source_sha256"]==MAP["source_sha256"]
ACTIVE_ROM={"rom":bytes(ORIGINAL),"name":"original.nes","sha":SHA}
STAGES={s["id"]:s for s in STAGE["stages"]};GROUPS={g["id"]:g for g in MAP["groups"]}
PALETTE=colors()
@app.before_request
def local_only():
    host=request.host.split(":")[0]
    if host not in ("127.0.0.1","localhost"):return jsonify(error="Localhost uniquement"),403
    origin=request.headers.get("Origin")
    if origin and origin not in ("http://"+request.host,"https://"+request.host):return jsonify(error="Origine interdite"),403
@app.after_request
def headers(response):
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Content-Security-Policy"]="default-src 'self'; img-src 'self' data: blob:; media-src 'self' data: blob:; style-src 'self'; script-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    return response
@app.errorhandler(ValueError)
def bad(exc):return jsonify(error=str(exc)),400
@app.errorhandler(413)
def big(exc):return jsonify(error="Projet trop volumineux (32 Mio maximum)"),413
@app.get("/")
def home():return send_file(HERE/"index.html")
@app.get("/app.js")
def js():return send_file(HERE/"app.js")
@app.get("/dx_theme.js")
def dx_js():return send_file(HERE/"dx_theme.js")
@app.get("/style.css")
def css():return send_file(HERE/"style.css")
def chr_bank_count(rom=None):
    data=ACTIVE_ROM["rom"] if rom is None else rom
    return max(128,(len(data)-HEADER["chr_file_offset"])//1024)

def decode_stage_name_from_rom(rom,s):
    for o in s["name"].get("occurrences",[]):
        if o.get("context")=="map_label":continue
        if "prg_offset_hex" in o and "max_bytes" in o:
            poff=16+int(o["prg_offset_hex"],16); n=o["max_bytes"]
            raw=rom[poff:poff+n]
            chars=[]; ok=True
            for b in raw:
                if b==63:chars.append(" ")
                elif 0<=b<=25:chars.append(chr(65+b))
                else:ok=False;break
            if ok and chars:
                txt="".join(chars).rstrip()
                if txt:return txt
    return s["name"]["original"]

def decode_team_from_rom(rom,t):
    from team_codec import decode as team_decode
    from inventory_teams import FONT,G
    rev_font={v:k for k,v in FONT.items()}
    parts=[]; abbr=None
    for o in t["occurrences"]:
        if o["context"]=="victory":
            off=16+int(o["prg_offset_hex"],16)
            raw=rom[off:off+3]
            if all(b==0x5b or 65<=b<=90 for b in raw):
                abbr="".join(" " if b==0x5b else chr(b) for b in raw).rstrip()
            else:
                abbr=o["original_text"]
            continue
        try:
            w=o["window"]; off=16+int(w["prg_offset_hex"],16)
            plain=team_decode(rom[off:off+w["encoded_bytes"]])
            if o["storage_type"]=="prg_text":
                sl=plain[o["field_offset"]:o["field_offset"]+o["field_length"]]
                parts.append("".join(rev_font.get(b,"?") for b in sl).rstrip())
            else:
                blank=int(o["pad_byte_hex"],16); n=o["max_tile_columns"]
                r0=plain[o["row_offsets"][0]:o["row_offsets"][0]+n]
                r1=plain[o["row_offsets"][1]:o["row_offsets"][1]+n]
                glyph_map={}
                for ch,(t0,t1) in G.items():
                    b0=bytes(blank if x==0x9f else x for x in bytes.fromhex(t0))
                    b1=bytes(blank if x==0x9f else x for x in bytes.fromhex(t1))
                    glyph_map[(b0,b1)]=ch
                i=0; out=[]
                while i<n:
                    if i+2<=n and (r0[i:i+2],r1[i:i+2]) in glyph_map:
                        out.append(glyph_map[(r0[i:i+2],r1[i:i+2])]); i+=2
                    elif (r0[i:i+1],r1[i:i+1]) in glyph_map:
                        out.append(glyph_map[(r0[i:i+1],r1[i:i+1])]); i+=1
                    elif r0[i]==blank and r1[i]==blank:
                        i+=1
                    else:
                        out=None; break
                parts.append("".join(out).rstrip() if out is not None else o["original_text"])
        except Exception:
            parts.append(o["original_text"])
    name=" / ".join(parts) if parts else t["original_display_name"]
    return name,abbr

STATE_EXT_CHAR={0x48:" ",0xEA:".",0xEF:"'",0xF4:"-",0xF6:"É",0xEB:"È",0xF5:"Î",0xED:"Ô"}
def decode_affiliation_from_rom(rom,a,idx=None):
    if idx is not None and 0<=idx<50:
        ptr_off=16+0x1D50C+2*(0x14+idx)
        cpu=rom[ptr_off]|(rom[ptr_off+1]<<8)
        off=16+0x1C000+(cpu-0xC000) if 0xC000<=cpu<=0xFFFF else 16+int(a["prg_offset_hex"],16)
    else:
        off=16+int(a["prg_offset_hex"],16)
    raw=rom[off:off+14]
    if all(b in STATE_EXT_CHAR or 0xc0<=b<=0xd9 for b in raw):
        name="".join(STATE_EXT_CHAR[b] if b in STATE_EXT_CHAR else chr(65+b-0xc0) for b in raw).rstrip()
    else:
        name=a["original_text"]
    aoff=16+(0x1DD59+3*idx if idx is not None and 0<=idx<50 else int(a["abbreviation_prg_offset_hex"],16))
    araw=rom[aoff:aoff+2]
    abbr=araw.decode("ascii") if all(65<=b<=90 for b in araw) else a["original_abbreviation"]
    return name,abbr

def live_cursor_positions(rom):
    pos={}
    for k,v in MAP["cursor_positions"].items():
        i=int(k); off=16+0x1D41D+2*i
        pos[k]={**v,"y":rom[off],"x":rom[off+1]}
    return pos

def live_screen_preview(rom, ctx):
    try:
        return screen_preview(rom, ctx)
    except Exception:
        # Handle relocated Bank 2 screen descriptor streams (e.g. Québec map mod)
        from inventory_maps import render as map_render
        prg=rom[16:16+131072]
        nt=bytearray.fromhex(ctx["nametable_hex"])
        desc_map={
            "p3_state_probe_states": 0x42F7,
            "p2_stage_0_intro": 0x4213,
            "p2_stage_1_intro": 0x4229,
            "p2_stage_2_intro": 0x423F,
            "p2_stage_3_intro": 0x4255,
            "p2_stage_4_intro": 0x426B,
        }
        desc_off = desc_map.get(ctx["id"])
        if desc_off is not None:
            pos=desc_off+5
            while pos<len(prg) and prg[pos]!=0xFF:
                ppu=prg[pos]|(prg[pos+1]<<8); cpu=prg[pos+2]|(prg[pos+3]<<8)
                plain,_=decode_stream(prg,cpu,[2,3,14,15],ppu)
                rel=ppu-ctx["page"]
                if 0<=rel<1024:
                    n=min(len(plain),1024-rel)
                    nt[rel:rel+n]=plain[:n]
                pos+=4
            if ctx["id"]=="p3_state_probe_states":
                # Overlay live default 1P (row 22, col 12) & 2P (row 25, col 12) city names from $D50C!
                for row, idx_off in ((22, 0x1C9CB), (25, 0x1C9CF)):
                    idx=prg[idx_off]
                    if idx<50:
                        po=0x1D50C+2*(0x14+idx)
                        scpu=prg[po]|(prg[po+1]<<8)
                        soff=0x1C000+(scpu-0xC000)
                        for j in range(14):
                            b=prg[soff+j]
                            nt[row*32+12+j]=0xFF if b==0x48 else b
            pal_off=16+int(ctx["palette_prg_offset_hex"],16)
            return map_render(bytes(nt), ctx["banks"], rom[pal_off:pal_off+16], rom)
        raise

def bank_usage(rom=None):
    data=ACTIVE_ROM["rom"] if rom is None else rom
    total=chr_bank_count(data)
    d={i:[] for i in range(total)}
    for s in STAGES.values():
        for b in s["chr_banks"]["background_1k_banks"]:d[b].append(s["name"]["original"]+" / fond")
        for slot,bb in s["chr_banks"]["sprite_2k_register_history"].items():
            for b in bb:
                for x in (b&254,(b&254)+1):
                    d[x].append(s["name"]["original"]+" / sprites")
    for g in GROUPS.values():
        for c in g["contexts"]:
            for b in c["banks"]:d[b].append(g["name"]+" / écran")
    observed=ROOT/"workspace/chr_usage.json"
    if observed.exists():
        usages=json.loads(observed.read_text())
        if usages["source_sha256"]==SHA:
            for k,v in usages["banks"].items():
                # Keep context details compact in UI; all proof remains in workspace.
                d[int(k)].extend(sorted(set(x.split("/")[0]+" / "+x.rsplit("(",1)[-1].rstrip(")") for x in v)))
    if total>128:
        from mmc3_stage_engine import MMC3_STAGES,is_mmc3_split_stage_in_rom
        band_labels=("Bande 3 (bannière/logos)","Bande 3 (bannière/logos)","Bande 2 (public repos)","Bande 2 (public repos)","Bande 1 (horizon/décor)","Bande 1 (horizon/décor)","Bande 2 (public joie)","Bande 2 (public joie)")
        for sid,meta in MMC3_STAGES.items():
            base=128+meta["slot"]*8
            active=is_mmc3_split_stage_in_rom(data,sid)
            sname=STAGES[sid]["name"]["original"]
            prefix=f"{sname} / MMC3 {'actif' if active else 'slot libre'}"
            for k,lbl in enumerate(band_labels):
                if base+k<total:d[base+k].append(f"{prefix} · {lbl}")
    return {str(k):sorted(set(v)) for k,v in d.items()}
@app.get("/api/architecture")
def architecture():
    """Live reverse-engineering cartography extracted from the currently loaded ROM."""
    from mmc3_stage_engine import MMC3_STAGES, CHR_SLOTS, is_mmc3_split_stage_in_rom
    rom=ACTIVE_ROM["rom"]
    prg=rom[16:16+131072];chr_data=rom[16+131072:]
    total_chr_banks=len(chr_data)//1024
    roles={
        0:"Moteur audio APU (musiques, effets sonores, tables de canaux)",
        1:"Séquences musicales & données audio (paire logique 0, tag $BFFF=$00)",
        2:"Chargeur de terrains ($8010), décodeur RLE ($8419) & flux nametable",
        3:"Suite des flux nametable & écrans (paire logique 1, tag $BFFF=$01)",
        4:"Tables metasprites & animations des joueurs/balle",
        5:"Suite metasprites & 3 373 o libres (paire logique 2, tag $BFFF=$02)",
        6:"Menus, sélection d'équipe, mode VS & carte USA",
        7:"VIDE (8 191 o libres · RLE sans perte terrains 0–4 en mode MMC3 4-Bandes, tag $03)",
        8:"Boucle de match, physique de balle 3D, IA adversaire & collisions",
        9:"Données IA / physique & 7 513 o libres (paire logique 4, tag $BFFF=$04)",
        10:"Rendu live de match : vague public ($9C0C/$9D45) & restauration POINT",
        11:"VIDE (8 191 o libres · Hook NMI $A000, tables $A100 et RLE terrains 5–7, tag $05)",
        12:"Progression tournoi, cinématiques intro/fin & récompenses",
        13:"Textes & données tournoi + 1 520 o libres (paire logique 6, tag $BFFF=$06)",
        14:"Banque fixe basse ($C000–$DFFF) : HUD ($D4B0), table RLE $D2C0 & tail $DA8A",
        15:"Banque fixe haute ($E000–$FFFF) : RESET, NMI ($FCF7), IRQ 3-splits ($FF84)",
    }
    prg_banks=[]
    for b in range(16):
        chunk=prg[b*8192:(b+1)*8192]
        nz=sum(1 for x in chunk if x!=0)
        best0=cur0=0
        for x in chunk:
            cur0=cur0+1 if x==0 else 0
            if cur0>best0:best0=cur0
        prg_banks.append({"bank":b,"pair":b//2,"prg_offset":f"0x{b*8192:05X}","used_bytes":nz,"free_zero_run":best0,"last_byte_tag":f"0x{chunk[-1]:02X}","role":roles[b]})
    empty_chr=[b for b in range(total_chr_banks) if not any(chr_data[b*1024:(b+1)*1024])]
    active_mmc3=[sid for sid in MMC3_STAGES if is_mmc3_split_stage_in_rom(rom,sid)]
    nmi_tasks=[
        {"bit":0,"addr":"$EBEC","role":"Recharge banques CHR sprites 2 Ko ($0324→R0, $0325→R1)"},
        {"bit":1,"addr":"$EDDF","role":"DMA palette BG/SPR vers $3F00 (table 0x1EE5B + 16×$0510)"},
        {"bit":2,"addr":"$FF05","role":"Trampoline Bank 10 $8006 (vague public / mises à jour match)"},
        {"bit":3,"addr":"$FEF0","role":"Trampoline Bank 10 $8003 (overlay POINT & restauration)"},
        {"bit":4,"addr":"$D4B0","role":"Écriture dynamique des chiffres de score en VRAM"},
        {"bit":5,"addr":"$E945","role":"Activation propre du rendu PPU ($E3 |= $18) en VBlank"},
    ]
    ram_map=[
        {"addr":"$0054","role":"Sélection du terrain avant chargement"},
        {"addr":"$007B–$007C","role":"Score courant P1 / P2"},
        {"addr":"$00E2 / $00E3","role":"Registres shadow PPUCTRL ($2000) / PPUMASK ($2001)"},
        {"addr":"$00E6 / $00E7 / $00E8","role":"Registres shadow MMC3 : $8000 select, R6 ($8000), R7 ($A000)"},
        {"addr":"$031E–$0321","role":"Banques BG CHR 1 Ko actives (R2, R3, R4, R5)"},
        {"addr":"$0503–$0506","role":"Caméra / scroll X, Y et sélection de nametable"},
        {"addr":"$0507","role":"ID du terrain actif en match (0=Daytona … 12=Exercise)"},
        {"addr":"$0509 / $050B","role":"Phase & compteur de la vague d'animation du public"},
        {"addr":"$0510","role":"Index de palette active du terrain"},
        {"addr":"$0516","role":"Masque 6 bits de l'ordonnanceur VBlank NMI"},
        {"addr":"$07F9–$07FB","role":"Moteur MMC3 4-Bandes : phase IRQ (0..2), base CHR, masque anim public"},
    ]
    return jsonify(sha=SHA,active_rom_sha=ACTIVE_ROM["sha"],active_rom_name=ACTIVE_ROM["name"],is_original=ACTIVE_ROM["sha"]==SHA,mapper="Nintendo MMC3 (iNES Mapper 4 · TLROM)",prg_kib=128,chr_kib=total_chr_banks,expanded_chr_kib=256,mmc3_4band=True,active_mmc3_stages=active_mmc3,prg_banks=prg_banks,empty_chr_banks=empty_chr,mmc3_slots=CHR_SLOTS,mmc3_stages=MMC3_STAGES,nmi_tasks=nmi_tasks,ram_map=ram_map)
@app.post("/api/project/save")
def project_save():
    obj=request.get_json()
    if not isinstance(obj,dict) or obj.get("source_sha256")!=SHA:
        raise ValueError("Projet incompatible avec la ROM originale")
    target=ROOT/"spike_project.json"
    dump_json(target,obj)
    return jsonify(ok=True,path="spike_project.json",size=target.stat().st_size)

@app.get("/api/project/default")
def project_default():
    # Load local project if present so editor reflects real current work.
    for p in [ROOT/"spike_project.json", ROOT/"build/project.json"]:
        if p.exists():
            try:
                obj=json.loads(p.read_text())
                if isinstance(obj,dict) and obj.get("source_sha256")==SHA:
                    return jsonify(project=obj, path=str(p.relative_to(ROOT)))
            except Exception:
                pass
    return jsonify(project=None)

@app.get("/api/catalog")
def catalog():
    rom=ACTIVE_ROM["rom"]
    teams=[]
    for t in TEAM["teams"]:
        if t["category"]=="circuit":continue
        occ=[o for o in t["occurrences"] if o["context"]!="victory"]
        real_name,real_abbr=decode_team_from_rom(rom,t)
        teams.append({"id":t["id"],"name":real_name,"original_name":t["original_display_name"],"category":t["category"],"limits":[o.get("max_tile_columns",o["max_bytes"]) for o in occ],"allowed":next((o.get("allowed_characters") for o in occ if o.get("allowed_characters")),None),"abbreviation":real_abbr,"original_abbreviation":next((o["original_text"] for o in t["occurrences"] if o["context"]=="victory"),None)})
    aff=[]
    for idx_a,a in enumerate(TEAM["affiliations"]):
        rname,rabbr=decode_affiliation_from_rom(rom,a,idx_a if ACTIVE_ROM["sha"]!=SHA else None)
        aff.append({"id":a["id"],"name":rname,"original_name":a["original_text"],"abbr":rabbr,"original_abbr":a["original_abbreviation"]})
    from mmc3_stage_engine import is_mmc3_stage_supported,is_mmc3_split_stage_in_rom,MMC3_STAGES
    stages=[]
    for s in STAGES.values():
        poff=16+int(s["palettes"]["prg_offset_hex"],16)
        real_pal=[f"{b:02x}" for b in rom[poff:poff+16]]
        real_name=decode_stage_name_from_rom(rom,s)
        mmc3_act=is_mmc3_split_stage_in_rom(rom,s["id"])
        chr_base=rom[16+0x16100+MMC3_STAGES[s["id"]]["stage_idx"]] if mmc3_act else None
        stages.append({"id":s["id"],"name":real_name,"original_name":s["name"]["original"],"name_editable":s["name"]["editable"],"indices":s["stage_indices"],"slots":len(s["safe_chr_tiles"]),"editable_tiles":[t["tile_id"] for t in s["safe_chr_tiles"]],"palette":real_pal,"original_palette":s["palettes"]["original_16_bytes_hex"],"palette_editable":s["palettes"]["editable_indices"],"dynamic":s["palettes"]["dynamic"],"cells":s["nametable"]["editable_cells"],"panorama_expanded":s["id"]=="los_angeles","mmc3_supported":is_mmc3_stage_supported(s["id"]),"mmc3_active":mmc3_act,"mmc3_chr_base":chr_base})
    groups=[]
    for g in GROUPS.values():
        pals=[]
        for p in g["palette_records"]:
            poff=16+int(p["prg_offset_hex"],16)
            pals.append({**p,"current_hex":rom[poff:poff+16].hex()})
        groups.append({"id":g["id"],"name":g["name"],"rect":g["rect_tiles"],"slots":len(g["safe_tiles"]),"editable_tiles":[t["tile_id"] for t in g["safe_tiles"]],"palettes":pals,"contexts":[{"id":c["id"],"oam":c["oam_shadow_active"]} for c in g["contexts"]]})
    from quebec_map import get_quebec_preset
    return jsonify(sha=SHA,rom_sha=ACTIVE_ROM["sha"],rom_name=ACTIVE_ROM["name"],is_original=ACTIVE_ROM["sha"]==SHA,chr_bank_count=chr_bank_count(rom),teams=teams,affiliations=aff,stages=stages,groups=groups,palette=PALETTE,bank_usage=bank_usage(rom),cursor_positions=live_cursor_positions(rom),quebec_preset=get_quebec_preset(rom))

@app.get("/api/quebec/base-map")
def quebec_base_map():
    from quebec_map import render_quebec_base_image
    return png_response(render_quebec_base_image())
def png_response(im):
    f=io.BytesIO();im.save(f,format="PNG");f.seek(0);return send_file(f,mimetype="image/png")
def bank_image(rom,b,indices=False):
    total=chr_bank_count(rom)
    if not 0<=b<total:raise ValueError("Banque CHR hors limites")
    im=Image.new("RGB",(64,64));gray=[(0,0,0),(85,85,85),(170,170,170),(255,255,255)]
    for t in range(64):
        off=HEADER["chr_file_offset"]+b*1024+t*16
        tile=Image.new("RGB",(8,8));tile.putdata([gray[p] for p in decode_tile(rom[off:off+16])]);im.paste(tile,(t%8*8,t//8*8))
    return im
@app.get("/api/resource/<kind>/<ident>/<variant>")
def resource(kind,ident,variant):
    if kind=="chr":
        try:b=int(ident)
        except:raise ValueError("Banque CHR invalide")
        rom=ACTIVE_ROM["rom"]
        if variant=="tiles":
            if not 0<=b<chr_bank_count(rom):raise ValueError("Banque CHR hors limites")
            a=HEADER["chr_file_offset"]+1024*b
            return jsonify(tiles=[list(decode_tile(rom[a+i*16:a+(i+1)*16])) for i in range(64)])
        return png_response(bank_image(rom,b))
    if kind=="stage":
        s=STAGES.get(ident)
        if s is None:raise ValueError("Terrain inconnu")
        if variant=="panorama-mask-backdrop":
            return png_response(region_mask(s,placement="backdrop"))
        if variant in ("panorama-mask","panorama-mask-expanded","panorama-mask-stable","panorama-mask-expanded-stable","panorama-mask-fidelity"):
            return png_response(region_mask(s,"expanded" in variant or "fidelity" in variant,"stable" in variant,"fidelity" in variant))
        if variant=="ref" and ACTIVE_ROM["sha"]!=SHA:
            return png_response(stage_preview(ACTIVE_ROM["rom"],s))
        paths={"ref":s["reference_png"],"mask":s["editable_mask_png"],"sheet":s["chr_sheet_png"],"template":s["template_png"]}
    elif kind=="screen":
        g=GROUPS.get(ident)
        if g is None:raise ValueError("Écran inconnu")
        paths={"ref":g["reference_png"],"mask":g["mask_png"],"sheet":g["sheet_png"],"template":g["template_png"]}
        if variant=="ref" and ACTIVE_ROM["sha"]!=SHA:
            return png_response(live_screen_preview(ACTIVE_ROM["rom"],g["contexts"][0]))
        if variant.startswith("context-"):
            c=next((x for x in g["contexts"] if x["id"]==variant[8:]),None)
            if c is None:raise ValueError("Contexte inconnu")
            return png_response(live_screen_preview(ACTIVE_ROM["rom"],c))
    else:raise ValueError("Type de ressource inconnu")
    if variant not in paths:raise ValueError("Variante inconnue")
    return send_file(ROOT/paths[variant],mimetype="image/png")
def image_from_data(value):
    if not isinstance(value,str) or not value.startswith("data:image/") or ";base64," not in value:raise ValueError("Image PNG/JPEG/WebP encodée requise")
    try:buf=base64.b64decode(value.split(",",1)[1],validate=True)
    except Exception as exc:raise ValueError("Image base64 invalide") from exc
    if len(buf)>10*1024*1024:raise ValueError("Image trop volumineuse")
    try:
        im=Image.open(io.BytesIO(buf))
        if im.width*im.height>16_000_000:raise ValueError("Image dépasse 16 mégapixels")
        return im.convert("RGBA")
    except Exception as exc:raise ValueError("Image illisible") from exc

def prepare_overlay(im,s,kind,reg=None,detail=1):
    """User picture -> editable canvas. Explicitly clip to proven mask."""
    size=(512,240) if kind=="stage" else (256,240)
    if reg is None:
        reg=[0,0,392,112] if kind=="stage" else [x*8 for x in s["rect_tiles"]]
    if not isinstance(reg,list) or len(reg)!=4 or any(type(x)!=int or x%8 for x in reg):raise ValueError("Région alignée sur 8 pixels")
    x,y,w,h=reg
    if min(x,y)<0 or min(w,h)<=0 or x+w>size[0] or y+h>size[1]:raise ValueError("Région hors écran")
    # The browser explicitly chooses crop/import; fully transparent input tiles remain transparent.
    if type(detail)!=int or detail not in (1,2,4,8):raise ValueError("Réduction de détail invalide")
    pic=ImageOps.fit(im,(max(1,w//detail),max(1,h//detail)),method=Image.Resampling.LANCZOS)
    if detail>1:pic=pic.resize((w,h),Image.Resampling.NEAREST)
    canvas=Image.new("RGBA",size);canvas.paste(pic,(x,y))
    mask=Image.open(ROOT/(s["editable_mask_png"] if kind=="stage" else s["mask_png"])).convert("L")
    alpha=ImageChops.multiply(canvas.getchannel("A"),mask)
    # 8x8 tile atomicity: partial alpha becomes opaque in touched tiles, outside remains transparent.
    # Threshold preserves user transparent blocks; partial pixels are composited over reference.
    ref=Image.open(ROOT/s["reference_png"]).convert("RGBA")
    composite=Image.alpha_composite(ref,canvas)
    result=Image.new("RGBA",size)
    for yy in range(0,size[1],8):
        for xx in range(0,size[0],8):
            box=(xx,yy,xx+8,yy+8)
            if alpha.crop(box).getextrema()[1]>0 and mask.crop(box).getextrema()==(255,255):
                result.paste(composite.crop(box).convert("RGB"),(xx,yy))
    return result

def as_dict(obj,key):
    d=obj.get(key,{})
    if not isinstance(d,dict):raise ValueError(f"{key} invalide")
    return d
def build_project(project):
    if not isinstance(project,dict) or project.get("source_sha256")!=SHA:raise ValueError("Projet incompatible avec la ROM originale")
    incremental = ACTIVE_ROM["sha"] != SHA
    base_rom = ACTIVE_ROM["rom"] if incremental else ORIGINAL
    te=copy.deepcopy(TEAM);st=copy.deepcopy(STAGE);mp=copy.deepcopy(MAP)
    d=as_dict(project,"teams");a=as_dict(project,"affiliations")
    ids={t["id"]:t for t in te["teams"] if t["category"]!="circuit"}
    if set(d)-ids.keys():raise ValueError("Équipe inconnue")
    for id,v in d.items():
        if not isinstance(v,dict):raise ValueError("Équipe invalide")
        t=ids[id];t["new_display_name"]=v.get("name",t["original_display_name"])
        for o in t["occurrences"]:
            if o["context"]=="victory":o["new_text"]=v.get("abbr",o["original_text"])
    ai={x["id"]:x for x in te["affiliations"]}
    if set(a)-ai.keys():raise ValueError("Affiliation inconnue")
    for id,v in a.items():
        if not isinstance(v,dict):raise ValueError("Affiliation invalide")
        ai[id]["new_text"]=v.get("name",ai[id]["original_text"]);ai[id]["new_abbreviation"]=v.get("abbr",ai[id]["original_abbreviation"])
    work=ROOT/"build/web_editor_sessions";work.mkdir(exist_ok=True)
    panoramas=[]; panorama_reports={}; direct_mmc3_palettes=[]
    from mmc3_stage_engine import is_mmc3_split_stage_in_rom, MMC3_STAGES
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        tmp=Path(tmp)
        for kind,config,key in [("stage",st,"stages"),("screen",mp,"screens")]:
            items=config["stages" if kind=="stage" else "groups"];idx={s["id"]:s for s in items}
            updates=as_dict(project,key)
            if set(updates)-idx.keys():raise ValueError("Ressource inconnue")
            for id,v in updates.items():
                if not isinstance(v,dict):raise ValueError("Ressource invalide")
                s=idx[id]
                if kind=="stage":
                    s["name"]["new"]=v.get("name",s["name"]["original"])
                    if v.get("image_kind")=="panorama" and v.get("image"):
                        if v.get("mode","panorama")!="panorama":raise ValueError("Mode panorama requis")
                        opts=dict(v.get("panorama_options",{}))
                        if not isinstance(opts,dict):raise ValueError("Options panorama invalides")
                        if incremental: opts["_allow_overwrite"]=True
                        panoramas.append((STAGES[id],image_from_data(v["image"]),opts))
                        continue
                    if incremental and is_mmc3_split_stage_in_rom(base_rom, id) and v.get("palette"):
                        direct_mmc3_palettes.append((STAGES[id], v["palette"]))
                        continue
                    s["palettes"]["new_16_bytes_hex"]=v.get("palette",s["palettes"]["original_16_bytes_hex"])
                else:
                    palettes=v.get("palettes",{})
                    if not isinstance(palettes,dict):raise ValueError("Palette écran invalide")
                    for p in s["palette_records"]:p["new_hex"]=palettes.get(p["prg_offset_hex"],p["original_hex"])
                if v.get("image"):
                    im=image_from_data(v["image"])
                    mode=v.get("mode","full_nametable");s["edit_mode"]=mode
                    image_kind=v.get("image_kind","photo")
                    if mode not in ("full_nametable","tile_swap"):raise ValueError("Mode d’image invalide")
                    if image_kind not in ("photo","overlay","sheet"):raise ValueError("Type d’image invalide")
                    if image_kind=="sheet" and mode!="tile_swap":raise ValueError("Planche CHR : mode remplacement de tuiles requis")
                    path=tmp/f"{kind}_{id}.png"
                    if v.get("image_kind")=="sheet":
                        if im.size!=(128,128):raise ValueError("Planche 128×128 requise")
                        im.convert("RGB").save(path);s["tile_sheet_png"]=str(path.relative_to(ROOT))
                    else:
                        if v.get("image_kind")=="overlay":
                            size=(512,240) if kind=="stage" else (256,240)
                            if im.size!=size:raise ValueError("Overlay aux dimensions exactes requis")
                            # Erasing the whole drawing is a legitimate reset, not an invalid image.
                            if im.getchannel("A").getbbox() is None:
                                s["edit_mode"]="none"
                                continue
                            result=im
                        else:result=prepare_overlay(im,s,kind,v.get("region"),v.get("detail",1))
                        result.save(path);s["custom_asset_png"]=str(path.relative_to(ROOT))
        tp=tmp/"teams.json";sp=tmp/"stages.json";mpath=tmp/"map.json"
        dump_json(tp,te);dump_json(sp,st);dump_json(mpath,mp)
        rom,rules=apply_teams(ORIGINAL,tp)
        if incremental:
            # Start from ACTIVE_ROM so pre-existing modifications in the loaded ROM are preserved!
            merged=bytearray(base_rom)
            for r in rules: merged[r["start"]:r["end"]]=rom[r["start"]:r["end"]]
            rom=bytes(merged)
            # Apply stage/map/chr/prg edits delta-merged onto base_rom
            s_rom,sr=apply_stages(ORIGINAL,ORIGINAL,sp)
            merged=bytearray(rom)
            for r in sr: merged[r["start"]:r["end"]]=s_rom[r["start"]:r["end"]]
            rom=bytes(merged); rules=merge_rules(rules,sr)
        else:
            rom,r=apply_stages(ORIGINAL,rom,sp);rules+=r
        for stage,pal_hex in direct_mmc3_palettes:
            p_bytes=bytes(int(x,16)&63 for x in pal_hex)
            if len(p_bytes)!=16:raise ValueError("Palette 16 couleurs requise")
            merged=bytearray(rom)
            poff=16+int(stage["palettes"]["prg_offset_hex"],16)
            merged[poff:poff+16]=p_bytes
            rules=merge_rules(rules,[{"start":poff,"end":poff+16,"category":"stage_palette","source_rule":stage["id"]+":mmc3_pal"}])
            for extra in MMC3_STAGES.get(stage["id"],{}).get("extra_palette_offsets",[]):
                if 16+extra!=poff:
                    merged[16+extra:16+extra+16]=p_bytes
                    rules=merge_rules(rules,[{"start":16+extra,"end":16+extra+16,"category":"stage_palette","source_rule":stage["id"]+":mmc3_pal_extra"}])
            rom=bytes(merged)
        for stage,im,opts in panoramas:
            rom,r,metrics,_=panorama(ORIGINAL,rom,stage,im,opts);rules=merge_rules(rules,r)
            panorama_reports[stage["id"]]=metrics
        qcfg=project.get("quebec_map")
        quebec_report=None
        if incremental:
            m_rom,mr=apply_map(ORIGINAL,ORIGINAL,mpath)
            merged=bytearray(rom)
            for r in mr: merged[r["start"]:r["end"]]=m_rom[r["start"]:r["end"]]
            rom=bytes(merged); rules=merge_rules(rules,mr)
            c_rom,cr=apply_chr(ORIGINAL,ORIGINAL,as_dict(project,"chr"),project.get("expert") is True)
            merged=bytearray(rom)
            for r in cr: merged[r["start"]:r["end"]]=c_rom[r["start"]:r["end"]]
            rom=bytes(merged); rules=merge_rules(rules,cr)
            p_rom,pr=apply_prg(ORIGINAL,ORIGINAL,as_dict(project,"prg"),project.get("expert") is True)
            merged=bytearray(rom)
            for r in pr: merged[r["start"]:r["end"]]=p_rom[r["start"]:r["end"]]
            rom=bytes(merged); rules=merge_rules(rules,pr)
            if isinstance(qcfg,dict) and qcfg.get("enabled"):
                from quebec_map import apply_quebec_map
                rom,quebec_report=apply_quebec_map(rom,cities=qcfg.get("cities"),default_1p=qcfg.get("default_1p"),default_2p=qcfg.get("default_2p"),title=qcfg.get("title") or "CHOIX DE RÉGION")
            # Compute diff/IPS cleanly against the loaded base_rom (and full IPS against ORIGINAL)
            changed=[i for i in range(max(len(base_rom),len(rom))) if (base_rom[i] if i<len(base_rom) else 0)!=(rom[i] if i<len(rom) else 0)]
            if len(rom)>len(base_rom) and len(rom)-1 not in changed: changed.append(len(rom)-1)
            ranges=[]
            for i in changed:
                if ranges and i==ranges[-1]["end"]+1:ranges[-1]["end"]=i
                else:ranges.append({"start":i,"end":i})
            report={"original_sha256":ACTIVE_ROM["sha"],"patched_sha256":sha256(rom),"total_bytes_changed":len(changed),"incremental_base":ACTIVE_ROM["name"],"code_logic_untouched_verified":False,"verification_scope":"Build incrémental sur la ROM chargée ("+ACTIVE_ROM["name"]+").","modified_ranges":[{"region":"chr" if r["start"]>=HEADER["chr_file_offset"] else ("prg" if r["start"]>=16 else "header"),"file_offset_start_hex":hex(r["start"]),"file_offset_end_hex":hex(r["end"]),"length_bytes":r["end"]-r["start"]+1,"category":"incremental_edit","source_rule":ACTIVE_ROM["name"]} for r in ranges]}
            patch=ips(base_rom,rom,report)
            if panorama_reports:report["panoramas"]=panorama_reports
            if quebec_report:report["quebec_map"]=quebec_report
            if apply_ips(base_rom,patch)!=rom:raise RuntimeError("Échec vérification IPS")
            return rom,patch,report
        rom,r=apply_map(ORIGINAL,rom,mpath);rules=merge_rules(rules,r)
        rom,r=apply_chr(ORIGINAL,rom,as_dict(project,"chr"),project.get("expert") is True);rules=merge_rules(rules,r)
        rom,r=apply_prg(ORIGINAL,rom,as_dict(project,"prg"),project.get("expert") is True);rules=merge_rules(rules,r)
        if isinstance(qcfg,dict) and qcfg.get("enabled"):
            from quebec_map import apply_quebec_map
            rom,quebec_report=apply_quebec_map(rom,cities=qcfg.get("cities"),default_1p=qcfg.get("default_1p"),default_2p=qcfg.get("default_2p"),title=qcfg.get("title") or "CHOIX DE RÉGION")
            # Guardrail: rebuild rule coverage for any byte that now differs from ORIGINAL
            # and is not yet covered by existing rules (prevents "Modification interdite 0x..."
            # whenever quebec_map overlaps partial edits from teams/affiliations/screens).
            covered=bytearray(len(rom))
            for r in rules:
                a=max(0,r["start"]); b=min(len(rom),r["end"])
                if a<b: covered[a:b]=b"\x01"*(b-a)
            qi=0; qn=len(rom)
            while qi<qn:
                if ORIGINAL[qi]==rom[qi] or covered[qi]:
                    qi+=1; continue
                qj=qi+1
                while qj<qn and ORIGINAL[qj]!=rom[qj] and not covered[qj]:
                    qj+=1
                rules.append({"start":qi,"end":qj,"category":"quebec_map","source_rule":"quebec_map"})
                qi=qj
            # Also drop any old rule whose bytes were reverted back to ORIGINAL
            rules=[r for r in rules if any(ORIGINAL[k]!=rom[k] for k in range(r["start"],min(r["end"],len(rom))))]
        report=diff(ORIGINAL,rom,rules);patch=ips(ORIGINAL,rom,report)
        if panorama_reports:report["panoramas"]=panorama_reports
        if quebec_report:report["quebec_map"]=quebec_report
        if apply_ips(ORIGINAL,patch)!=rom:raise RuntimeError("Échec vérification IPS")
        return rom,patch,report
@app.post("/api/compile")
def compile_project():
    obj=request.get_json()
    try:rom,patch,report=build_project(obj)
    except (ValueError,AssertionError,TypeError,KeyError,RecursionError) as e:return jsonify(error=str(e) or "Contrainte de validation violée"),400
    return jsonify(rom=base64.b64encode(rom).decode(),patch=base64.b64encode(patch).decode(),report=report)
def stage_preview(rom,s):
    from mmc3_stage_engine import is_mmc3_split_stage_in_rom,render_mmc3_stage
    if is_mmc3_split_stage_in_rom(rom,s["id"]):
        return render_mmc3_stage(rom,s,HEADER["chr_file_offset"])
    nt=bytearray(2048);root=True
    for c in s["nametable"]["streams"]:
        if root:
            dst=int(c["ppu_offset_hex"],16)
            plain,_=decode_stream(rom[16:131088],int(c["cpu_pointer_hex"],16),[2,3,14,15],dst)
            nt[dst-0x2000:dst-0x2000+len(plain)]=plain
        root=bytes.fromhex(c["chain_hex"])[2]==0
    banks=list(s["chr_banks"]["background_1k_banks"])
    if s["id"]=="los_angeles":
        from panorama_fit import LA_AUDIT
        off=16+LA_AUDIT["table_prg_offset"];v=list(rom[off:off+2])
        if v==LA_AUDIT["new_banks"]:banks[2:]=v
    tiles=b"".join(rom[HEADER["chr_file_offset"]+b*1024:HEADER["chr_file_offset"]+(b+1)*1024] for b in banks)
    off=16+int(s["palettes"]["prg_offset_hex"],16)
    return stage_image(nt,tiles,rom[off:off+16])
@app.post("/api/stage-optimize")
def stage_optimize():
    """Search candidates, then compile the full project to detect conflicts.
    The caller decides whether to commit the returned options."""
    from panorama_optimize import optimize
    obj=request.get_json()
    try:
        project=copy.deepcopy(obj["project"]);ident=obj["id"];stage=STAGES[ident]
        if project.get("source_sha256")!=SHA:raise ValueError("Projet incompatible")
        v=project["stages"][ident]
        if v.get("image_kind")!="panorama" or not v.get("image"):raise ValueError("Importer une image en mode panorama")
        im=image_from_data(v["image"]);opts=v.get("panorama_options",{})
        if not isinstance(opts,dict):raise ValueError("Options panorama invalides")
        selected,target,optimization=optimize(ORIGINAL,stage,im,opts,stage_preview)
        v["panorama_options"]=selected;v["mode"]="panorama"
        rom,_,report=build_project(project)
        # Re-score the actual complete ROM, not a mock or source image.
        def as_png(im):
            b=io.BytesIO();im.save(b,format="PNG");return "data:image/png;base64,"+base64.b64encode(b.getvalue()).decode()
        if selected.get("mmc3_split"):
            from mmc3_stage_engine import align_and_resample
            chosen_target,_=align_and_resample(im,Image.open(ROOT/stage["reference_png"]),selected.get("trim",True),selected.get("crop"))
        else:
            chosen_target=fit_target(im,Image.open(ROOT/stage["reference_png"]),selected.get("trim",True),selected.get("crop"),selected.get("resampling","pixel"),selected.get("placement","scene"))
        return jsonify(options=selected,optimization=optimization,image=as_png(stage_preview(rom,stage)),target=as_png(chosen_target),common_target=as_png(target),report=report)
    except (ValueError,AssertionError,TypeError,KeyError,RecursionError) as e:return jsonify(error=str(e) or "Contrainte de validation violée"),400

@app.post("/api/preview")
def preview():
    obj=request.get_json()
    try:
        rom,_,report=build_project(obj["project"]);kind=obj["kind"];ident=obj["id"]
        if kind=="stage":im=stage_preview(rom,STAGES[ident])
        elif kind=="screen":
            g=GROUPS[ident];cid=obj.get("context");c=next((x for x in g["contexts"] if x["id"]==cid),g["contexts"][0]);im=live_screen_preview(rom,c)
        elif kind=="chr":im=bank_image(rom,int(ident))
        else:raise ValueError("Type de prévisualisation inconnu")
        f=io.BytesIO();im.save(f,format="PNG")
        result={"image":"data:image/png;base64,"+base64.b64encode(f.getvalue()).decode(),"report":report}
        if kind=="stage" and ident in report.get("panoramas",{}):
            v=obj["project"]["stages"][ident];opts=v.get("panorama_options",{})
            if opts.get("mmc3_split"):
                from mmc3_stage_engine import align_and_resample
                target,_=align_and_resample(image_from_data(v["image"]),Image.open(ROOT/STAGES[ident]["reference_png"]),opts.get("trim",True),opts.get("crop"))
            else:
                target=fit_target(image_from_data(v["image"]),Image.open(ROOT/STAGES[ident]["reference_png"]),opts.get("trim",True),opts.get("crop"),opts.get("resampling","pixel"),opts.get("placement","scene"))
            b=io.BytesIO();target.save(b,format="PNG")
            result["target"]="data:image/png;base64,"+base64.b64encode(b.getvalue()).decode()
        return jsonify(**result)
    except (ValueError,AssertionError,TypeError,KeyError,RecursionError) as e:return jsonify(error=str(e) or "Contrainte de validation violée"),400
@app.get("/api/rom/status")
def rom_status():
    return jsonify(name=ACTIVE_ROM["name"], sha=ACTIVE_ROM["sha"], is_original=ACTIVE_ROM["sha"]==SHA, size=len(ACTIVE_ROM["rom"]))

@app.post("/api/rom/load")
def rom_load():
    obj=request.get_json() or {}
    if "rom" not in obj: raise ValueError("ROM manquante")
    data=base64.b64decode(obj["rom"], validate=False)
    # Accept original size or MMC3-expanded CHR (256 KiB CHR => 393232 bytes)
    allowed_sizes={len(ORIGINAL), 16+131072+262144}
    if len(data) not in allowed_sizes:
        raise ValueError("Taille ROM invalide (attendu %d octets, ou ROM MMC3 étendue 393232)" % len(ORIGINAL))
    if data[:4] != ORIGINAL[:4] or data[6:8] != ORIGINAL[6:8]:
        raise ValueError("En-tête iNES incompatible (pas la même ROM de base)")
    # For expanded ROM, require valid MMC3 mapper/size markers
    if len(data) != len(ORIGINAL):
        if data[5] not in (0x10,0x20):
            raise ValueError("ROM étendue non reconnue (CHR banks inattendus)")
    # Accept same game ROM (including modified). Keep ORIGINAL as clean build source.
    ACTIVE_ROM["rom"]=bytes(data)
    ACTIVE_ROM["name"]=str(obj.get("name") or "rom_chargee.nes")[:80]
    ACTIVE_ROM["sha"]=sha256(data)
    return jsonify(name=ACTIVE_ROM["name"], sha=ACTIVE_ROM["sha"], is_original=ACTIVE_ROM["sha"]==SHA, expanded=len(data)!=len(ORIGINAL))

@app.post("/api/rom/reset")
def rom_reset():
    ACTIVE_ROM["rom"]=bytes(ORIGINAL)
    ACTIVE_ROM["name"]="original.nes"
    ACTIVE_ROM["sha"]=SHA
    return jsonify(name=ACTIVE_ROM["name"], sha=ACTIVE_ROM["sha"], is_original=True, size=len(ACTIVE_ROM["rom"]))

@app.get("/api/rom/stage_values/<ident>")
def rom_stage_values(ident):
    from mmc3_stage_engine import is_mmc3_split_stage_in_rom,MMC3_STAGES
    s=STAGES.get(ident)
    if s is None: raise ValueError("Terrain inconnu")
    rom=ACTIVE_ROM["rom"]
    off=16+int(s["palettes"]["prg_offset_hex"],16)
    pal=[f"{b:02x}" for b in rom[off:off+16]]
    name=decode_stage_name_from_rom(rom,s)
    mmc3_act=is_mmc3_split_stage_in_rom(rom,ident)
    chr_base=rom[16+0x16100+MMC3_STAGES[ident]["stage_idx"]] if mmc3_act else None
    return jsonify(id=ident, palette=pal, name=name, mmc3_active=mmc3_act, chr_base=chr_base, sha=ACTIVE_ROM["sha"], is_original=ACTIVE_ROM["sha"]==SHA)

@app.post("/api/rom/preview")
def rom_preview_current():
    """Preview the CURRENT loaded ROM state (real values), without applying project."""
    obj=request.get_json() or {}
    kind=obj.get("kind"); ident=obj.get("id")
    rom=ACTIVE_ROM["rom"]
    if kind=="stage": im=stage_preview(rom, STAGES[ident])
    elif kind=="screen":
        g=GROUPS[ident]; cid=obj.get("context")
        c=next((x for x in g["contexts"] if x["id"]==cid), g["contexts"][0])
        im=live_screen_preview(rom,c)
    elif kind=="chr": im=bank_image(rom,int(ident))
    else: raise ValueError("Type de prévisualisation inconnu")
    f=io.BytesIO(); im.save(f,format="PNG")
    return jsonify(image="data:image/png;base64,"+base64.b64encode(f.getvalue()).decode(), sha=ACTIVE_ROM["sha"], name=ACTIVE_ROM["name"], is_original=ACTIVE_ROM["sha"]==SHA)

@app.post("/api/stage-emulator")
def stage_emulator():
    """Local offline FCEUX validation; no user-supplied command, paths or Lua."""
    obj=request.get_json()
    try:
        stage=STAGES[obj["id"]];rom,_,report=build_project(obj["project"])
    except (ValueError,AssertionError,TypeError,KeyError,RecursionError) as e:return jsonify(error=str(e) or "Projet invalide"),400
    fceux=shutil.which("fceux")
    if not fceux:return jsonify(error="FCEUX n'est pas installé localement"),503
    work=ROOT/"build/web_editor_sessions";work.mkdir(exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=work) as directory:
            d=Path(directory);(d/"test.nes").write_bytes(rom);(d/"config").mkdir()
            env=dict(os.environ,SPIKE_WEB_CAPTURE=str(d),SPIKE_WEB_STAGE=str(stage["stage_indices"][0]),QT_QPA_PLATFORM="offscreen",SDL_AUDIODRIVER="dummy",SDL_VIDEODRIVER="dummy",XDG_CONFIG_HOME=str(d/"config"))
            cmd=[fceux,"--no-config","--config-dir",str(d/"config"),"--sound","0","--loadlua",str(ROOT/"tests/lua/web_panorama_preview.lua"),str(d/"test.nes")]
            log=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=35,cwd=ROOT)
            status=(d/"status.txt").read_text().split() if (d/"status.txt").exists() else []
            if log.returncode or len(status)!=3 or status[0]!="PASS":raise RuntimeError("Le match n'a pas abouti dans FCEUX")
            captures={}
            for name in ("initial","gameplay","late"):
                raw=(d/(name+".gd")).read_bytes()
                if len(raw)!=11+256*240*4:raise RuntimeError("Capture FCEUX invalide")
                im=Image.frombytes("RGB",(256,240),raw[11:],"raw","XRGB")
                b=io.BytesIO();im.save(b,format="PNG");captures[name]="data:image/png;base64,"+base64.b64encode(b.getvalue()).decode()
            return jsonify(captures=captures,score=[int(status[1],16),int(status[2],16)],stage_fixture=stage["stage_indices"][0]<12,sha256=report["patched_sha256"])
    except (OSError,RuntimeError,ValueError,subprocess.TimeoutExpired) as e:return jsonify(error="Test FCEUX : "+str(e)),500
def _decode_metasprite_poses(rom):
    """Decode all clean, non-duplicate metasprite poses from PRG Bank 4 ($8048).
    Returns (match_poses, victory_poses) where match_poses use character banks 64..100
    and victory_poses (P23, P29, P30, P31) use victory bank 110+111."""
    b4=rom[16+4*8192:16+6*8192]
    def s8(v): return v-256 if v>=128 else v
    pose_names={
        0:"Debout (garde)",1:"Course 1",2:"Course 2",3:"Course 3",
        4:"Saut / Smash 1",5:"Saut / Smash 2",6:"Saut / Smash 3",
        7:"Réception 1",8:"Réception 2",9:"Passe 1",10:"Passe 2",
        11:"Plongeon aérien",12:"Genou au sol",13:"Contre au filet",
        16:"Service 1",17:"Service 2",18:"Service 3",19:"Manchette",
        20:"Glissade",21:"Au sol",22:"Attente / Repos",23:"Victoire · Debout",
        24:"Célébration match",25:"Roulade (saut)",26:"Roulade (groupé)",27:"Smash arrière",
        29:"Victoire · Bras croisés",30:"Victoire · Poing levé",31:"Victoire · Saut",
    }
    victory_ids={23,29,30,31}
    skip_dups={14,15,28}  # Exact pointer duplicates of 13 and 27
    t0=0x8048-0x8000
    match_poses=[]; victory_poses=[]
    for idx in range(32):
        if idx in skip_dups:continue
        pt=b4[t0+idx*6]|(b4[t0+idx*6+1]<<8)
        pa=b4[t0+idx*6+2]|(b4[t0+idx*6+3]<<8)
        px=b4[t0+idx*6+4]|(b4[t0+idx*6+5]<<8)
        if not (0x8000<=pt<0xC000 and 0x8000<=pa<0xC000 and 0x8000<=px<0xC000):break
        cnt=b4[pt-0x8000]
        if cnt==0 or cnt>32:break
        sprites=[]
        min_x=999; max_x=-999; min_y=999; max_y=-999
        for k in range(cnt):
            tid=b4[pt-0x8000+1+k]&0x7F
            attr=b4[pa-0x8000+k]
            dx=s8(b4[px-0x8000+2*k])
            dy=s8(b4[px-0x8000+2*k+1])
            sy=-dy
            min_x=min(min_x,dx); max_x=max(max_x,dx+8)
            min_y=min(min_y,sy); max_y=max(max_y,sy+8)
            sprites.append({"tile":tid,"pal":attr&3,"hflip":bool(attr&0x40),"vflip":bool(attr&0x80),"dx":dx,"sy":sy})
        pad=4
        entry={
            "id":idx,
            "name":pose_names.get(idx,f"Pose {idx:02d}"),
            "width":(max_x-min_x)+pad*2,
            "height":(max_y-min_y)+pad*2,
            "ox":pad-min_x,
            "oy":pad-min_y,
            "sprites":sprites,
        }
        if idx in victory_ids:victory_poses.append(entry)
        else:match_poses.append(entry)
    return match_poses,victory_poses

def _decode_referee_poses():
    """Exact assembled PLAY / POINT Girl metasprite pose (Banks 104+105, tiles $08..$5E)
    captured directly from FCEUX match OAM with all 4 real hardware OAM palettes."""
    # (x, y, tile_id_in_bank104_105, pal_idx_0_to_3)
    raw = [
        (104, 92, 0x08, 3), (112, 92, 0x09, 3), (120, 92, 0x0A, 3), (128, 92, 0x0B, 3),
        (104, 100, 0x18, 3), (112, 100, 0x19, 0), (120, 100, 0x1A, 0), (128, 100, 0x1B, 3), (136, 100, 0x3C, 3), (144, 100, 0x1E, 2), (152, 100, 0x1F, 2),
        (104, 108, 0x28, 3), (112, 108, 0x29, 2), (120, 108, 0x2A, 2), (128, 108, 0x2B, 3), (136, 108, 0x2D, 3), (144, 108, 0x2E, 2), (152, 108, 0x2F, 2),
        (104, 116, 0x38, 3), (112, 116, 0x39, 2), (120, 116, 0x3A, 2), (128, 116, 0x3B, 3), (136, 116, 0x3D, 3), (144, 116, 0x3E, 2),
        (104, 124, 0x49, 1), (112, 124, 0x4A, 1), (120, 124, 0x4B, 2), (128, 124, 0x4C, 1), (136, 124, 0x4D, 2), (144, 124, 0x4E, 2),
        (96, 132, 0x58, 1), (104, 132, 0x59, 1), (112, 132, 0x5A, 1), (120, 132, 0x5B, 1), (128, 132, 0x5C, 1), (136, 132, 0x5D, 2), (144, 132, 0x5E, 2),
    ]
    min_x = min(r[0] for r in raw); max_x = max(r[0] + 8 for r in raw)
    min_y = min(r[1] for r in raw); max_y = max(r[1] + 8 for r in raw)
    pad = 4
    sprites = [
        {"tile": tid, "pal": pal, "hflip": False, "vflip": False, "dx": x - min_x, "sy": y - min_y}
        for (x, y, tid, pal) in raw
    ]
    return [{
        "id": 0,
        "name": "Arbitre · PLAY / POINT (assemblée)",
        "width": (max_x - min_x) + pad * 2,
        "height": (max_y - min_y) + pad * 2,
        "ox": pad,
        "oy": pad,
        "sprites": sprites,
    }]

@app.get("/api/sprites/metasprites")
def sprites_metasprites():
    """Decode real PRG Bank 4 ($8048) player metasprites and 2 KiB (16x8 tile) sprite sheets from ACTIVE_ROM."""
    rom=ACTIVE_ROM["rom"]
    match_poses,victory_poses=_decode_metasprite_poses(rom)
    referee_poses=_decode_referee_poses()
    characters=[
        {"id":"p1","name":"Joueur 1 (George / Billy)","bank":64,"pose_set":"match","pal0":["0F","06","14","35"],"pal1":["0F","06","27","35"]},
        {"id":"p2","name":"Joueur 2 (Murphy / Jimmy)","bank":80,"pose_set":"match","pal0":["0F","06","14","35"],"pal1":["0F","06","27","35"]},
        {"id":"opp1","name":"Équipe B (Al / John)","bank":82,"pose_set":"match","pal0":["0F","03","12","37"],"pal1":["0F","06","27","35"]},
        {"id":"opp2","name":"Équipe C (Ed / Michael)","bank":84,"pose_set":"match","pal0":["0F","03","12","37"],"pal1":["0F","06","27","35"]},
        {"id":"opp3","name":"Adversaires 1 (Circuit USA)","bank":86,"pose_set":"match","pal0":["0F","03","12","37"],"pal1":["0F","06","27","35"]},
        {"id":"opp4","name":"Adversaires 2 (Circuit USA)","bank":88,"pose_set":"match","pal0":["0F","03","12","37"],"pal1":["0F","06","27","35"]},
        {"id":"opp5","name":"Adversaires 3 (Coupe monde)","bank":90,"pose_set":"match","pal0":["0F","03","12","37"],"pal1":["0F","06","27","35"]},
        {"id":"opp6","name":"Adversaires 4 (US Navy / USSR)","bank":100,"pose_set":"match","pal0":["0F","03","12","37"],"pal1":["0F","06","27","35"]},
        {"id":"referee","name":"Arbitre / Fille PLAY & POINT (assemblée)","bank":104,"pose_set":"referee","pal0":["0F","12","06","36"],"pal1":["0F","35","25","36"],"pal2":["0F","26","16","36"],"pal3":["0F","26","37","2A"]},
        {"id":"victory","name":"Victoire / Célébrations","bank":110,"pose_set":"victory","pal0":["0F","06","14","35"],"pal1":["0F","06","27","35"]},
    ]
    sheets=[
        {"id":"ref1","name":"Arbitre / Fille PLAY & POINT (tuiles brutes)","bank":104,"pal":["0F","26","16","36"]},
        {"id":"ref2","name":"Arbitre / Visière & Police match","bank":106,"pal":["0F","26","37","2A"]},
        {"id":"ball","name":"Ballon, KABOOOM!!, ZAP! & HUD","bank":108,"pal":["0F","16","27","30"]},
        {"id":"victory","name":"Célébrations & Victoire","bank":110,"pal":["0F","06","27","35"]},
        {"id":"intro","name":"Intro, Rollers & Police Menu","bank":112,"pal":["0F","16","28","30"]},
    ]
    return jsonify(poses=match_poses,victory_poses=victory_poses,referee_poses=referee_poses,characters=characters,sheets=sheets,palette=PALETTE,rom_sha=ACTIVE_ROM["sha"],rom_name=ACTIVE_ROM["name"])

@app.post("/api/sprites/propagate")
def sprites_propagate():
    """Generate all animations of a character automatically from a single edited pose.
    Transfers edited head design (hat/hair/face), torso outfit/jersey/stripes,
    shorts styling (pal 0), and limb/shoe styling onto all other poses of the 2 KiB bank pair."""
    import numpy as np
    from collections import Counter
    obj=request.get_json() or {}
    bank=int(obj.get("bank",64))
    src_pose_id=int(obj.get("source_pose_id",0))
    pose_set=obj.get("pose_set","match")
    cur_tiles_in=obj.get("tiles")
    rom=ACTIVE_ROM["rom"]
    if bank%2!=0 or not 0<=bank<chr_bank_count(rom)-1:raise ValueError("Paire 2 Ko invalide")
    if not isinstance(cur_tiles_in,list) or len(cur_tiles_in)!=128:raise ValueError("128 tuiles requises")

    a=HEADER["chr_file_offset"]+bank*1024
    orig_tiles=[list(decode_tile(rom[a+i*16:a+(i+1)*16])) for i in range(128)]
    cur_tiles=[list(map(lambda x:int(x)&3,t)) for t in cur_tiles_in]

    match_poses,victory_poses=_decode_metasprite_poses(rom)
    poses=victory_poses if pose_set=="victory" else match_poses
    src_pose=next((p for p in poses if p["id"]==src_pose_id),None)
    if src_pose is None:raise ValueError("Pose source introuvable")

    def render_grids(pose, tiles):
        w,h=pose["width"],pose["height"]
        val=np.zeros((h,w),dtype=np.uint8)
        pal=np.full((h,w),-1,dtype=np.int16)
        tid_g=np.full((h,w),-1,dtype=np.int16)
        tx_g=np.zeros((h,w),dtype=np.uint8)
        ty_g=np.zeros((h,w),dtype=np.uint8)
        for sp in reversed(pose["sprites"]):
            pix=tiles[sp["tile"]]
            sx,sy=pose["ox"]+sp["dx"],pose["oy"]+sp["sy"]
            for py in range(8):
                for px in range(8):
                    tx=7-px if sp["hflip"] else px
                    ty=7-py if sp["vflip"] else py
                    v=pix[ty*8+tx]&3
                    xx,yy=sx+px,sy+py
                    if 0<=xx<w and 0<=yy<h:
                        if v!=0 or tid_g[yy,xx]<0:
                            val[yy,xx]=v
                            pal[yy,xx]=sp["pal"]&3
                            tid_g[yy,xx]=sp["tile"]
                            tx_g[yy,xx]=tx
                            ty_g[yy,xx]=ty
        return val,pal,tid_g,tx_g,ty_g

    orig_v,orig_p,_,_,_=render_grids(src_pose,orig_tiles)
    edit_v,edit_p,_,_,_=render_grids(src_pose,cur_tiles)
    if np.array_equal(orig_v,edit_v):
        raise ValueError("Modifie d'abord cette pose avant de générer les autres animations.")

    # Measure source body bounding box
    nz_y,nz_x=np.where(orig_v>0)
    y0,y1=int(nz_y.min()),int(nz_y.max())
    H_body=max(1,y1-y0)
    head_y_end=y0+max(10,int(round(H_body*0.28)))
    torso_y_end=y0+int(round(H_body*0.56))

    # 1. Extract edited HEAD patch & check whether head changed
    hy_mask=(orig_v>0)
    head_nz_y,head_nz_x=np.where((np.arange(orig_v.shape[0])[:,None]<=head_y_end)&(orig_v>0))
    head_cx=int(round(head_nz_x.mean())) if len(head_nz_x) else orig_v.shape[1]//2
    head_top=int(head_nz_y.min()) if len(head_nz_y) else y0
    # Include any pixels painted slightly above original head (e.g. hat/helmet!)
    hy0=max(0,head_top-4); hy1=min(orig_v.shape[0],head_y_end+2)
    hx0=max(0,head_cx-9); hx1=min(orig_v.shape[1],head_cx+10)
    head_orig_patch=orig_v[hy0:hy1,hx0:hx1]
    head_edit_patch=edit_v[hy0:hy1,hx0:hx1]
    head_changed=int((head_orig_patch!=head_edit_patch).sum())

    # 2. Learn anatomical color/band transfer maps from source pose:
    #    - torso (pal==1, 28%..56% height) in 6 vertical bands
    #    - shorts (pal==0) in 3 vertical bands
    #    - legs/feet (pal==1, 56%..100% height) in 6 vertical bands
    #    - head color fallback (pal==1, 0%..28% height) in 4 vertical bands
    def learn_band_map(mask, y_start, y_end, n_bins):
        votes={}
        global_votes={}
        ys,xs=np.where(mask & (orig_v>0))
        span=max(1,y_end-y_start)
        for y,x in zip(ys,xs):
            ov=int(orig_v[y,x]); ev=int(edit_v[y,x])
            b=min(n_bins-1,max(0,int((y-y_start)*n_bins/span)))
            votes.setdefault((b,ov),Counter())[ev]+=1
            global_votes.setdefault(ov,Counter())[ev]+=1
        bmap={}
        for (b,ov),cnt in votes.items():
            best,c_best=cnt.most_common(1)[0]
            # Require majority agreement to remap color in that vertical band
            if c_best/sum(cnt.values())>=0.45:
                bmap[(b,ov)]=best
        gmap={}
        for ov,cnt in global_votes.items():
            best,c_best=cnt.most_common(1)[0]
            if c_best/sum(cnt.values())>=0.55:
                gmap[ov]=best
        return bmap,gmap

    yy_grid=np.arange(orig_v.shape[0])[:,None]
    torso_mask=(orig_p==1)&(yy_grid>head_y_end)&(yy_grid<=torso_y_end)
    legs_mask=(orig_p==1)&(yy_grid>torso_y_end)
    shorts_mask=(orig_p==0)
    head_mask=(orig_p==1)&(yy_grid<=head_y_end)

    torso_bmap,torso_gmap=learn_band_map(torso_mask,head_y_end,torso_y_end,6)
    legs_bmap,legs_gmap=learn_band_map(legs_mask,torso_y_end,y1,6)
    sh_ys=np.where(shorts_mask&(orig_v>0))[0]
    sh_y0,sh_y1=(int(sh_ys.min()),int(sh_ys.max())) if len(sh_ys) else (torso_y_end,torso_y_end+8)
    shorts_bmap,shorts_gmap=learn_band_map(shorts_mask,sh_y0,sh_y1,3)
    head_bmap,head_gmap=learn_band_map(head_mask,y0,head_y_end,4)

    # Protect source pose tiles so user's exact pose never drifts!
    src_tile_ids={sp["tile"] for sp in src_pose["sprites"]}
    out_tiles=[list(t) for t in cur_tiles]
    # Track per-tile pixel votes across all target poses (so shared tiles get consistent consensus)
    tile_votes={}

    def vote_px(tid,tx,ty,val):
        if tid in src_tile_ids or tid<0:return
        tile_votes.setdefault((tid,ty*8+tx),Counter())[val]+=1

    poses_updated=0
    for pose in poses:
        if pose["id"]==src_pose_id:continue
        pv,pp,ptid,ptx,pty=render_grids(pose,orig_tiles)
        pnz_y,pnz_x=np.where(pv>0)
        if not len(pnz_y):continue
        py0,py1=int(pnz_y.min()),int(pnz_y.max())
        px0,px1=int(pnz_x.min()),int(pnz_x.max())
        pH=max(1,py1-py0); pW=max(1,px1-px0)
        is_horizontal=(pW>pH*1.35)  # Diving/sliding poses (P11, P21)

        p_head_end=py0+max(10,int(round(pH*0.28)))
        p_torso_end=py0+int(round(pH*0.56))
        p_sh_ys=np.where((pp==0)&(pv>0))[0]
        p_sh_y0,p_sh_y1=(int(p_sh_ys.min()),int(p_sh_ys.max())) if len(p_sh_ys) else (p_torso_end,p_torso_end+8)

        changed_here=False
        # A. Anatomical band color/outfit transfer (torso, shorts, legs/shoes, head fallback)
        for y,x in zip(pnz_y,pnz_x):
            tid=int(ptid[y,x])
            if tid in src_tile_ids or tid<0:continue
            ov=int(pv[y,x]); pl=int(pp[y,x])
            nv=ov
            if pl==0:
                b=min(2,max(0,int((y-p_sh_y0)*3/max(1,p_sh_y1-p_sh_y0))))
                nv=shorts_bmap.get((b,ov),shorts_gmap.get(ov,ov))
            elif is_horizontal:
                # For horizontal dives, use global torso/leg/head remap by horizontal distance from shorts!
                sh_xs=np.where((pp==0)&(pv>0))[1]
                sh_cx=float(sh_xs.mean()) if len(sh_xs) else (px0+px1)/2.0
                if abs(x-sh_cx)<pW*0.28:
                    nv=torso_gmap.get(ov,ov)
                elif x<sh_cx:
                    nv=head_gmap.get(ov,torso_gmap.get(ov,ov))
                else:
                    nv=legs_gmap.get(ov,ov)
            else:
                if y<=p_head_end:
                    b=min(3,max(0,int((y-py0)*4/max(1,p_head_end-py0))))
                    nv=head_bmap.get((b,ov),head_gmap.get(ov,ov))
                elif y<=p_torso_end:
                    b=min(5,max(0,int((y-p_head_end)*6/max(1,p_torso_end-p_head_end))))
                    nv=torso_bmap.get((b,ov),torso_gmap.get(ov,ov))
                else:
                    b=min(5,max(0,int((y-p_torso_end)*6/max(1,py1-p_torso_end))))
                    nv=legs_bmap.get((b,ov),legs_gmap.get(ov,ov))
            if nv!=ov:
                vote_px(tid,int(ptx[y,x]),int(pty[y,x]),nv)
                changed_here=True

        # B. Direct HEAD bitmap transfer for upright poses when user drew custom headgear/face/hair!
        if head_changed>=4 and not is_horizontal and pose["id"] not in (25,26):
            p_hnz_y,p_hnz_x=np.where((np.arange(pv.shape[0])[:,None]<=p_head_end)&(pv>0))
            if len(p_hnz_x)>=12:
                p_hcx=int(round(p_hnz_x.mean()))
                p_htop=int(p_hnz_y.min())
                ph,pw=head_edit_patch.shape
                dy_off=(p_htop-(head_top-hy0))
                dx_off=(p_hcx-(head_cx-hx0))
                # Check whether target head tiles are predominantly hflipped vs source
                head_tids=[sp for sp in pose["sprites"] if pose["oy"]+sp["sy"]<=p_head_end]
                flip_head=bool(head_tids and sum(1 for sp in head_tids if sp["hflip"])>len(head_tids)/2)
                for ry in range(ph):
                    for rx in range(pw):
                        sx_r=pw-1-rx if flip_head else rx
                        ov_s=int(head_orig_patch[ry,sx_r])
                        ev_s=int(head_edit_patch[ry,sx_r])
                        if ov_s==ev_s:continue
                        ty_p=dy_off+ry; tx_p=dx_off+rx
                        if 0<=ty_p<pv.shape[0] and 0<=tx_p<pv.shape[1]:
                            tid=int(ptid[ty_p,tx_p])
                            if tid>=0 and tid not in src_tile_ids and pp[ty_p,tx_p]==1:
                                # Apply changed head pixel (including added hat/hair pixels onto existing head tiles!)
                                vote_px(tid,int(ptx[ty_p,tx_p]),int(pty[ty_p,tx_p]),ev_s)
                                changed_here=True
        if changed_here:poses_updated+=1

    updated_tiles=0
    touched_tids=set()
    for (tid,pix_idx),cnt in tile_votes.items():
        nv=cnt.most_common(1)[0][0]
        if out_tiles[tid][pix_idx]!=nv:
            out_tiles[tid][pix_idx]=nv
            touched_tids.add(tid)
    updated_tiles=len(touched_tids)
    return jsonify(bank=bank,tiles=out_tiles,updated_tiles=updated_tiles,poses_updated=poses_updated,head_transferred=head_changed>=4)

@app.post("/api/sprites/convert-image")
def sprites_convert_image():
    """Smart Image -> NES Sprite converter:
    Auto-removes uniform border background (flood-fill), auto-crops subject,
    preserves aspect ratio onto the target assembled pose (or 128x64 sheet),
    and quantizes to the real NES 3-color + transparent OAM palettes.
    """
    import numpy as np
    from collections import deque

    obj=request.get_json() or {}
    im=image_from_data(obj.get("image",""))
    bank=int(obj.get("bank",64))
    mode=str(obj.get("mode","pose"))
    remove_bg=bool(obj.get("remove_bg",True))
    bg_tol=max(8,min(120,int(obj.get("bg_tolerance",38))))
    fit_mode=str(obj.get("fit_mode","contain"))  # "contain", "silhouette", "stretch"
    pal0_hex=obj.get("pal0") or ["0F","06","14","35"]
    pal1_hex=obj.get("pal1") or ["0F","06","27","35"]
    pal2_hex=obj.get("pal2") or pal0_hex
    pal3_hex=obj.get("pal3") or pal1_hex
    pal0_rgb=np.array([PALETTE[int(h,16)&63] for h in pal0_hex],dtype=np.float32)
    pal1_rgb=np.array([PALETTE[int(h,16)&63] for h in pal1_hex],dtype=np.float32)
    pal2_rgb=np.array([PALETTE[int(h,16)&63] for h in pal2_hex],dtype=np.float32)
    pal3_rgb=np.array([PALETTE[int(h,16)&63] for h in pal3_hex],dtype=np.float32)

    rom=ACTIVE_ROM["rom"]
    if bank%2!=0 or not 0<=bank<chr_bank_count(rom)-1:raise ValueError("Paire 2 Ko invalide")
    base_off=HEADER["chr_file_offset"]+bank*1024
    raw_tiles=[list(decode_tile(rom[base_off+t*16:base_off+(t+1)*16])) for t in range(128)]
    in_tiles=obj.get("tiles")
    out_tiles=[list(t) for t in in_tiles] if (isinstance(in_tiles,list) and len(in_tiles)==128) else [list(t) for t in raw_tiles]

    arr=np.array(im.convert("RGBA"),dtype=np.uint8)
    H,W,_=arr.shape
    alpha=arr[:,:,3].copy()
    bg_removed=False

    # 1. Smart border flood-fill background removal when image lacks transparency
    if remove_bg and int((alpha<128).sum()) < int(H*W*0.05):
        # Sample border pixels to estimate background color (median of 4 corners + border midpoints)
        border_pts=np.concatenate([arr[0,:,:3],arr[-1,:,:3],arr[:,0,:3],arr[:,-1,:3]],axis=0)
        bg_rgb=np.median(border_pts,axis=0).astype(np.float32)
        dist=np.sqrt(np.sum((arr[:,:,:3].astype(np.float32)-bg_rgb[None,None,:])**2,axis=2))
        is_bg_cand=dist<=bg_tol
        vis=np.zeros((H,W),dtype=bool)
        q=deque()
        for x in range(W):
            if is_bg_cand[0,x]: vis[0,x]=True; q.append((0,x))
            if is_bg_cand[H-1,x]: vis[H-1,x]=True; q.append((H-1,x))
        for y in range(H):
            if is_bg_cand[y,0] and not vis[y,0]: vis[y,0]=True; q.append((y,0))
            if is_bg_cand[y,W-1] and not vis[y,W-1]: vis[y,W-1]=True; q.append((y,W-1))
        while q:
            cy,cx=q.popleft()
            for ny,nx in ((cy-1,cx),(cy+1,cx),(cy,cx-1),(cy,cx+1)):
                if 0<=ny<H and 0<=nx<W and not vis[ny,nx] and is_bg_cand[ny,nx]:
                    vis[ny,nx]=True; q.append((ny,nx))
        if int(vis.sum()) > int(H*W*0.04) and int(vis.sum()) < int(H*W*0.97):
            alpha[vis]=0
            bg_removed=True

    arr[:,:,3]=alpha
    cleaned=Image.fromarray(arr,"RGBA")

    # 2. Auto-crop to subject bounding box (unless stretch mode)
    nz_y,nz_x=np.where(alpha>=128)
    if len(nz_y)==0:raise ValueError("Image entièrement transparente après suppression du fond")
    if fit_mode!="stretch":
        y0,y1=int(nz_y.min()),int(nz_y.max())+1
        x0,x1=int(nz_x.min()),int(nz_x.max())+1
        cleaned=cleaned.crop((x0,y0,x1,y1))

    if mode=="sheet":
        tw,th=128,64
        canvas=Image.new("RGBA",(tw,th),(0,0,0,0))
        if fit_mode=="stretch":
            res_im=cleaned.resize((tw,th),Image.Resampling.LANCZOS)
            canvas.paste(res_im,(0,0),res_im)
        else:
            sc=min(tw/max(1,cleaned.width),th/max(1,cleaned.height))
            nw,nh=max(1,int(round(cleaned.width*sc))),max(1,int(round(cleaned.height*sc)))
            res_im=cleaned.resize((nw,nh),Image.Resampling.LANCZOS)
            canvas.paste(res_im,((tw-nw)//2,(th-nh)//2),res_im)
        ca=np.array(canvas,dtype=np.uint8)
        pal_c=pal1_rgb[1:4]  # indices 1,2,3
        w_rgb=np.array([0.30,0.59,0.11],dtype=np.float32)
        touched=set()
        for t in range(128):
            tx0,ty0=(t%16)*8,(t//16)*8
            blk=ca[ty0:ty0+8,tx0:tx0+8]
            px_out=[]
            for py in range(8):
                for px in range(8):
                    if blk[py,px,3]<128: px_out.append(0)
                    else:
                        c=blk[py,px,:3].astype(np.float32)
                        d=np.sum(((pal_c-c[None,:])**2)*w_rgb[None,:],axis=1)
                        px_out.append(int(np.argmin(d))+1)
            if px_out!=out_tiles[t]:
                out_tiles[t]=px_out; touched.add(t)
        return jsonify(bank=bank,tiles=out_tiles,updated_tiles=len(touched),bg_removed=bg_removed,subject_size=[cleaned.width,cleaned.height])

    # mode == "pose": map onto selected assembled metasprite pose!
    pose_id=int(obj.get("pose_id",0))
    pose_set=str(obj.get("pose_set","match"))
    if pose_set=="referee":
        meta_poses=_decode_referee_poses()
    else:
        match_poses,victory_poses=_decode_metasprite_poses(rom)
        meta_poses=victory_poses if pose_set=="victory" else match_poses
    pose=next((p for p in meta_poses if p["id"]==pose_id),meta_poses[0])
    pw,ph=pose["width"],pose["height"]

    # Determine target box (either active OAM silhouette or full pose box)
    oam_mask=np.zeros((ph,pw),dtype=bool)
    orig_sil=np.zeros((ph,pw),dtype=bool)
    for sp in pose["sprites"]:
        sx,sy=pose["ox"]+sp["dx"],pose["oy"]+sp["sy"]
        tile_raw=raw_tiles[sp["tile"]]
        for py in range(8):
            for px in range(8):
                xx,yy=sx+px,sy+py
                if 0<=xx<pw and 0<=yy<ph:
                    oam_mask[yy,xx]=True
                    tx=7-px if sp["hflip"] else px
                    ty=7-py if sp["vflip"] else py
                    if tile_raw[ty*8+tx]>0: orig_sil[yy,xx]=True

    if fit_mode=="silhouette" and orig_sil.any():
        sy_arr,sx_arr=np.where(orig_sil)
        bx0,bx1=int(sx_arr.min()),int(sx_arr.max())+1
        by0,by1=int(sy_arr.min()),int(sy_arr.max())+1
    else:
        sy_arr,sx_arr=np.where(oam_mask)
        bx0,bx1=int(sx_arr.min()),int(sx_arr.max())+1
        by0,by1=int(sy_arr.min()),int(sy_arr.max())+1

    bw,bh=max(1,bx1-bx0),max(1,by1-by0)
    canvas=Image.new("RGBA",(pw,ph),(0,0,0,0))
    if fit_mode=="stretch":
        res_im=cleaned.resize((bw,bh),Image.Resampling.LANCZOS)
        canvas.paste(res_im,(bx0,by0),res_im)
    else:
        sc=min(bw/max(1,cleaned.width),bh/max(1,cleaned.height))
        nw,nh=max(1,int(round(cleaned.width*sc))),max(1,int(round(cleaned.height*sc)))
        # Use NEAREST for tiny pixel-art uploads, LANCZOS for larger photos/illustrations
        resamp=Image.Resampling.NEAREST if (cleaned.width<=pw*2 and cleaned.height<=ph*2) else Image.Resampling.LANCZOS
        res_im=cleaned.resize((nw,nh),resamp)
        canvas.paste(res_im,(bx0+(bw-nw)//2,by0+(bh-nh)//2),res_im)

    ca=np.array(canvas,dtype=np.uint8)
    pals=[pal0_rgb,pal1_rgb,pal2_rgb,pal3_rgb]
    w_rgb=np.array([0.30,0.59,0.11],dtype=np.float32)

    # Clear pose tiles first so old silhouette pixels outside the new character don't linger
    touched=set()
    pose_tids={sp["tile"] for sp in pose["sprites"]}
    for tid in pose_tids:
        out_tiles[tid]=[0]*64

    # Map each pixel to topmost OAM sprite tile using its real OAM palette
    for y in range(ph):
        for x in range(pw):
            hit=None
            for sp in pose["sprites"]:
                lx,ly=x-(pose["ox"]+sp["dx"]),y-(pose["oy"]+sp["sy"])
                if 0<=lx<8 and 0<=ly<8:
                    hit=(sp,7-lx if sp["hflip"] else lx,7-ly if sp["vflip"] else ly)
                    break
            if hit is None: continue
            sp,tx,ty=hit
            if ca[y,x,3]<128:
                val=0
            else:
                c=ca[y,x,:3].astype(np.float32)
                pal_c=pals[sp["pal"]&3][1:4]
                d=np.sum(((pal_c-c[None,:])**2)*w_rgb[None,:],axis=1)
                val=int(np.argmin(d))+1
            out_tiles[sp["tile"]][ty*8+tx]=val
            touched.add(sp["tile"])

    return jsonify(bank=bank,pose_id=pose["id"],tiles=out_tiles,updated_tiles=len(touched),bg_removed=bg_removed,subject_size=[cleaned.width,cleaned.height])

@app.get("/api/sprite/pair/<int:bank>/tiles")
def sprite_pair_tiles(bank):
    rom=ACTIVE_ROM["rom"]
    if bank%2!=0 or not 0<=bank<chr_bank_count(rom)-1:raise ValueError("Paire 2 Ko invalide")
    a=HEADER["chr_file_offset"]+bank*1024
    return jsonify(bank=bank,tiles=[list(decode_tile(rom[a+i*16:a+(i+1)*16])) for i in range(128)])

@app.get("/api/sprite/pair/<int:bank>/png")
def sprite_pair_png(bank):
    rom=ACTIVE_ROM["rom"]
    if bank%2!=0 or not 0<=bank<chr_bank_count(rom)-1:raise ValueError("Paire 2 Ko invalide")
    pal=request.args.get("pal","0F,06,27,35").split(",")
    if len(pal)!=4:raise ValueError("Palette 4 couleurs requise")
    p=[int(x,16)&63 for x in pal]
    im=Image.new("RGB",(128,64))
    off=HEADER["chr_file_offset"]+bank*1024
    rgb=colors()
    for t in range(128):
        tile=Image.new("RGB",(8,8))
        tile.putdata([rgb[p[k]&63] for k in decode_tile(rom[off+t*16:off+t*16+16])])
        im.paste(tile,((t%16)*8,(t//16)*8))
    return png_response(im)

@app.get("/api/sprites/catalog")
def sprites_catalog():
    rom=ACTIVE_ROM["rom"]
    total=chr_bank_count(rom)
    usage=bank_usage(rom)
    banks=[]
    chr_data=rom[HEADER["chr_file_offset"]:]
    for b in range(total):
        labels=usage.get(str(b),[])
        empty=not any(chr_data[b*1024:(b+1)*1024])
        is_spr=any("/ sprites" in x or "SPR" in x for x in labels)
        is_bg=any("/ fond" in x or "écran" in x or "/ BG" in x for x in labels)
        if empty:role="empty"
        elif b>=128:role="background"
        elif is_spr and is_bg:role="shared"
        elif is_spr:role="sprite"
        elif is_bg:role="background"
        else:role="other"
        banks.append({"bank":b,"role":role,"labels":labels})
    presets=[
        {"id":"p1","name":"Joueur 1 (match)","colors":["0F","06","14","35"]},
        {"id":"p2","name":"Joueur 2 (match)","colors":["0F","06","27","35"]},
        {"id":"opp","name":"Adversaires (match)","colors":["0F","03","12","37"]},
        {"id":"ball","name":"Ballon & HUD","colors":["0F","03","37","26"]},
        {"id":"gray","name":"Niveaux de gris","colors":["0F","00","10","30"]},
    ]
    return jsonify(banks=banks,palette=PALETTE,presets=presets,rom_sha=ACTIVE_ROM["sha"],rom_name=ACTIVE_ROM["name"],is_original=ACTIVE_ROM["sha"]==SHA,chr_bank_count=total)

@app.get("/api/sprite/preview/<int:bank>")
def sprite_preview(bank):
    rom=ACTIVE_ROM["rom"]
    if not 0<=bank<chr_bank_count(rom):raise ValueError("Banque CHR hors limites")
    pal=request.args.get("pal","0F,30,16,0F").split(",")
    if len(pal)!=4:raise ValueError("Palette 4 couleurs requise")
    p=[int(x,16)&63 for x in pal]
    im=Image.new("RGB",(64,64))
    off=HEADER["chr_file_offset"]+bank*1024
    rgb=colors()
    for t in range(64):
        tile=Image.new("RGB",(8,8))
        tile.putdata([rgb[p[k]&63] for k in decode_tile(rom[off+t*16:off+t*16+16])])
        im.paste(tile,(t%8*8,t//8*8))
    return png_response(im)

@app.get("/api/music/tracks")
def music_tracks():
    from nes_audio import list_tracks
    tracks=list_tracks(ACTIVE_ROM["rom"], ORIGINAL)
    return jsonify(tracks=tracks,rom_name=ACTIVE_ROM["name"],rom_sha=ACTIVE_ROM["sha"],is_original=ACTIVE_ROM["sha"]==SHA)

@app.route("/api/music/play/<int:track_id>", methods=["GET","POST"])
def music_play(track_id):
    from nes_audio import render_track_wav
    rom=bytearray(ACTIVE_ROM["rom"])
    if request.method=="POST":
        obj=request.get_json() or {}
        prg_edits=obj.get("prg") or {}
        if isinstance(prg_edits,dict):
            for k,v in prg_edits.items():
                if not isinstance(k,str) or not isinstance(v,str):continue
                raw=bytes.fromhex(v)
                if k.startswith("bank:"):
                    b=int(k.split(":",1)[1])
                    if 0<=b<16 and len(raw)==8192: rom[16+b*8192:16+(b+1)*8192]=raw
                elif k.startswith("offset:"):
                    off=int(k.split(":",1)[1],16)
                    if 0<=off and off+len(raw)<=131072: rom[16+off:16+off+len(raw)]=raw
    wav_bytes=render_track_wav(bytes(rom), track_id, max_seconds=16.0)
    return send_file(io.BytesIO(wav_bytes), mimetype="audio/wav")

@app.post("/api/music/convert")
def music_convert():
    from nes_audio import convert_audio_to_nes_track
    obj=request.get_json() or {}
    track_id=int(obj.get("track_id",2))
    filename=str(obj.get("filename") or "audio.wav")[:120]
    b64=obj.get("audio")
    if not isinstance(b64,str) or not b64:raise ValueError("Fichier audio manquant")
    if "," in b64 and b64.startswith("data:"):b64=b64.split(",",1)[1]
    audio_bytes=base64.b64decode(b64, validate=False)
    if len(audio_bytes)>20*1024*1024:raise ValueError("Fichier audio trop volumineux (20 Mio max)")
    bpm_in=obj.get("bpm")
    bpm=int(bpm_in) if bpm_in not in (None,"",0) else None
    res=convert_audio_to_nes_track(ACTIVE_ROM["rom"], track_id, audio_bytes, filename, bpm_override=bpm)
    wav_b64="data:audio/wav;base64,"+base64.b64encode(res.pop("preview_wav")).decode()
    res["wav_url"]=wav_b64
    return jsonify(**res)

@app.get("/api/music/catalog")
def music_catalog():
    roles={
        0:"Moteur audio APU (musiques, effets sonores, tables de canaux)",
        1:"Séquences musicales & données audio (paire logique 0)",
        2:"Chargeur de terrains / décodeur RLE / flux nametable",
        3:"Suite flux nametable & écrans",
        4:"Tables metasprites & animations joueurs/balle",
        5:"Suite metasprites + zone libre",
        6:"Menus, sélection d'équipe, VS & carte USA",
        7:"Libre (RLE terrains 0-4 en mode MMC3)",
        8:"Boucle match, physique balle, IA, collisions",
        9:"Données IA / physique + zone libre",
        10:"Rendu match live (public/POINT)",
        11:"Libre (hook NMI MMC3 + tables/RLE)",
        12:"Progression tournoi, cinématiques intro/fin",
        13:"Textes & données tournoi + zone libre",
        14:"Banque fixe basse $C000-$DFFF",
        15:"Banque fixe haute $E000-$FFFF (vecteurs/NMI/IRQ)",
    }
    rom=ACTIVE_ROM["rom"]
    prg=rom[16:16+HEADER["prg_size_bytes"]]
    banks=[]
    for b in range(16):
        chunk=prg[b*8192:(b+1)*8192]
        nz=sum(1 for x in chunk if x!=0)
        banks.append({"bank":b,"role":roles.get(b,""),"size":8192,"used_bytes":nz,"audio":b in (0,1),"editable_expert":True,"modified_vs_original":chunk!=ORIGINAL[16+b*8192:16+(b+1)*8192]})
    return jsonify(banks=banks,sha=ACTIVE_ROM["sha"],rom_name=ACTIVE_ROM["name"],is_original=ACTIVE_ROM["sha"]==SHA)

@app.get("/api/prg/bank/<int:bank>")
def prg_bank_export(bank):
    n=HEADER["prg_size_bytes"]//8192
    if not 0<=bank<n:raise ValueError("Banque PRG hors limites")
    data=ACTIVE_ROM["rom"][16+bank*8192:16+(bank+1)*8192]
    return jsonify(bank=bank,size=len(data),hex=data.hex(),rom_sha=ACTIVE_ROM["sha"],rom_name=ACTIVE_ROM["name"])

@app.get("/api/decor/decompose/<stage_id>")
def decor_decompose(stage_id):
    from mmc3_stage_engine import is_mmc3_split_stage_in_rom,MMC3_STAGES,STAGE_RLE_BANK_ADDR
    s=STAGES.get(stage_id)
    if s is None:raise ValueError("Terrain inconnu")
    rom=ACTIVE_ROM["rom"]
    prg=rom[16:16+131072]
    pal_off=16+int(s["palettes"]["prg_offset_hex"],16)
    real_pal=[f"{b:02x}" for b in rom[pal_off:pal_off+16]]
    real_name=decode_stage_name_from_rom(rom,s)
    nt=bytearray(2048); streams=[]
    mmc3_act=is_mmc3_split_stage_in_rom(rom,stage_id)
    if mmc3_act:
        meta=MMC3_STAGES[stage_id]; desc_off=meta["desc_offsets"][0]; st_idx=meta["stage_idx"]
        rle_bank=prg[0x1C000+(STAGE_RLE_BANK_ADDR-0xC000)+st_idx] or 3
        chr_base=prg[0x16100+st_idx]
        banks=list(prg[desc_off:desc_off+4])
        pos=desc_off+5
        while prg[pos]!=0xFF:
            ppu=prg[pos]|(prg[pos+1]<<8); cpu=prg[pos+2]|(prg[pos+3]<<8)
            bk=[2,rle_bank,14,15] if cpu>=0xA000 else [2,3,14,15]
            plain,_=decode_stream(prg,cpu,bk,ppu)
            nt[ppu-0x2000:ppu-0x2000+len(plain)]=plain
            streams.append({"ppu_offset_hex":hex(ppu),"cpu_pointer_hex":hex(cpu),"prg_bank":rle_bank if cpu>=0xA000 else 2,"exclusive":True,"length":len(plain)})
            pos+=4
        return jsonify(stage=s["id"],name=real_name,rom_name=ACTIVE_ROM["name"],rom_sha=ACTIVE_ROM["sha"],mmc3_4band=True,banks=banks,mmc3_private_banks=list(range(chr_base,chr_base+8)),palette=real_pal,editable_indices=list(range(16)),editable_cells=s["nametable"]["editable_cells"],nametable_hex=bytes(nt).hex(),streams=streams)
    root=True
    for c in s["nametable"]["streams"]:
        if root:
            dst=int(c["ppu_offset_hex"],16)
            plain,_=decode_stream(prg,int(c["cpu_pointer_hex"],16),[2,3,14,15],dst)
            nt[dst-0x2000:dst-0x2000+len(plain)]=plain
        root=bytes.fromhex(c["chain_hex"])[2]==0
    banks=list(s["chr_banks"]["background_1k_banks"])
    if s["id"]=="los_angeles":
        from panorama_fit import LA_AUDIT
        off=16+LA_AUDIT["table_prg_offset"]; v=list(rom[off:off+2])
        if v==LA_AUDIT["new_banks"]:banks[2:]=v
    return jsonify(stage=s["id"],name=real_name,rom_name=ACTIVE_ROM["name"],rom_sha=ACTIVE_ROM["sha"],mmc3_4band=False,banks=banks,palette=real_pal,editable_indices=s["palettes"]["editable_indices"],editable_cells=s["nametable"]["editable_cells"],nametable_hex=bytes(nt).hex(),streams=[{"ppu_offset_hex":c["ppu_offset_hex"],"prg_offset_hex":c["prg_offset_hex"],"cpu_pointer_hex":c["cpu_pointer_hex"],"exclusive":c["exclusive"],"length":len(bytes.fromhex(c["decoded_hex"]))} for c in s["nametable"]["streams"]])

if __name__=="__main__":
    port=int(os.getenv("SPIKE_WEB_PORT","8766"))
    print(f"Éditeur local Super Spike : http://127.0.0.1:{port} (ROM source vérifiée)")
    try:app.run(host="127.0.0.1",port=port,debug=False,threaded=False)
    except PermissionError as e:raise SystemExit("Le système interdit l'ouverture du port local. Lance ./launch_editor.sh dans ton terminal CachyOS normal, hors sandbox.") from e
