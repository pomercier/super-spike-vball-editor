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
    response.headers["Content-Security-Policy"]="default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    return response
@app.errorhandler(ValueError)
def bad(exc):return jsonify(error=str(exc)),400
@app.errorhandler(413)
def big(exc):return jsonify(error="Projet trop volumineux (32 Mio maximum)"),413
@app.get("/")
def home():return send_file(HERE/"index.html")
@app.get("/app.js")
def js():return send_file(HERE/"app.js")
@app.get("/style.css")
def css():return send_file(HERE/"style.css")
def bank_usage():
    d={i:[] for i in range(128)}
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
    return {str(k):sorted(set(v)) for k,v in d.items()}
@app.get("/api/architecture")
def architecture():
    """Live reverse-engineering cartography of Super Spike V'Ball (NES MMC3)."""
    from mmc3_stage_engine import MMC3_STAGES, CHR_SLOTS
    prg=ORIGINAL[16:16+131072];chr_data=ORIGINAL[16+131072:]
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
    empty_chr=[b for b in range(128) if not any(chr_data[b*1024:(b+1)*1024])]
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
    return jsonify(sha=SHA,mapper="Nintendo MMC3 (iNES Mapper 4 · TLROM)",prg_kib=128,chr_kib=128,expanded_chr_kib=256,mmc3_4band=True,prg_banks=prg_banks,empty_chr_banks=empty_chr,mmc3_slots=CHR_SLOTS,mmc3_stages=MMC3_STAGES,nmi_tasks=nmi_tasks,ram_map=ram_map)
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
    teams=[]
    for t in TEAM["teams"]:
        if t["category"]=="circuit":continue
        occ=[o for o in t["occurrences"] if o["context"]!="victory"]
        ab=next((o["original_text"] for o in t["occurrences"] if o["context"]=="victory"),None)
        teams.append({"id":t["id"],"name":t["original_display_name"],"category":t["category"],"limits":[o.get("max_tile_columns",o["max_bytes"]) for o in occ],"allowed":next((o.get("allowed_characters") for o in occ if o.get("allowed_characters")),None),"abbreviation":ab})
    aff=[{"id":a["id"],"name":a["original_text"],"abbr":a["original_abbreviation"]} for a in TEAM["affiliations"]]
    from mmc3_stage_engine import is_mmc3_stage_supported
    stages=[{"id":s["id"],"name":s["name"]["original"],"name_editable":s["name"]["editable"],"indices":s["stage_indices"],"slots":len(s["safe_chr_tiles"]),"editable_tiles":[t["tile_id"] for t in s["safe_chr_tiles"]],"palette":s["palettes"]["original_16_bytes_hex"],"palette_editable":s["palettes"]["editable_indices"],"dynamic":s["palettes"]["dynamic"],"cells":s["nametable"]["editable_cells"],"panorama_expanded":s["id"]=="los_angeles","mmc3_supported":is_mmc3_stage_supported(s["id"])} for s in STAGES.values()]
    groups=[{"id":g["id"],"name":g["name"],"rect":g["rect_tiles"],"slots":len(g["safe_tiles"]),"editable_tiles":[t["tile_id"] for t in g["safe_tiles"]],"palettes":g["palette_records"],"contexts":[{"id":c["id"],"oam":c["oam_shadow_active"]} for c in g["contexts"]]} for g in GROUPS.values()]
    return jsonify(sha=SHA,teams=teams,affiliations=aff,stages=stages,groups=groups,palette=PALETTE,bank_usage=bank_usage(),cursor_positions=MAP["cursor_positions"])
def png_response(im):
    f=io.BytesIO();im.save(f,format="PNG");f.seek(0);return send_file(f,mimetype="image/png")
def bank_image(rom,b,indices=False):
    if not 0<=b<128:raise ValueError("Banque CHR hors limites")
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
        if variant=="tiles":
            if not 0<=b<128:raise ValueError("Banque CHR hors limites")
            a=HEADER["chr_file_offset"]+1024*b
            rom=ACTIVE_ROM["rom"]
            return jsonify(tiles=[list(decode_tile(rom[a+i*16:a+(i+1)*16])) for i in range(64)])
        return png_response(bank_image(ACTIVE_ROM["rom"],b))
    if kind=="stage":
        s=STAGES.get(ident)
        if s is None:raise ValueError("Terrain inconnu")
        if variant=="panorama-mask-backdrop":
            return png_response(region_mask(s,placement="backdrop"))
        if variant in ("panorama-mask","panorama-mask-expanded","panorama-mask-stable","panorama-mask-expanded-stable","panorama-mask-fidelity"):
            return png_response(region_mask(s,"expanded" in variant or "fidelity" in variant,"stable" in variant,"fidelity" in variant))
        paths={"ref":s["reference_png"],"mask":s["editable_mask_png"],"sheet":s["chr_sheet_png"],"template":s["template_png"]}
    elif kind=="screen":
        g=GROUPS.get(ident)
        if g is None:raise ValueError("Écran inconnu")
        paths={"ref":g["reference_png"],"mask":g["mask_png"],"sheet":g["sheet_png"],"template":g["template_png"]}
        if variant.startswith("context-"):
            c=next((x for x in g["contexts"] if x["id"]==variant[8:]),None)
            if c is None:raise ValueError("Contexte inconnu")
            return png_response(screen_preview(ACTIVE_ROM["rom"],c))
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
    panoramas=[]; panorama_reports={}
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
                        opts=v.get("panorama_options",{})
                        if not isinstance(opts,dict):raise ValueError("Options panorama invalides")
                        panoramas.append((STAGES[id],image_from_data(v["image"]),opts))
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
        rom,r=apply_stages(ORIGINAL,rom,sp);rules+=r
        for stage,im,opts in panoramas:
            rom,r,metrics,_=panorama(ORIGINAL,rom,stage,im,opts);rules+=r
            panorama_reports[stage["id"]]=metrics
        rom,r=apply_map(ORIGINAL,rom,mpath);rules=merge_rules(rules,r)
        rom,r=apply_chr(ORIGINAL,rom,as_dict(project,"chr"),project.get("expert") is True);rules=merge_rules(rules,r)
        rom,r=apply_prg(ORIGINAL,rom,as_dict(project,"prg"),project.get("expert") is True);rules=merge_rules(rules,r)
        report=diff(ORIGINAL,rom,rules);patch=ips(ORIGINAL,rom,report)
        if panorama_reports:report["panoramas"]=panorama_reports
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
            g=GROUPS[ident];cid=obj.get("context");c=next((x for x in g["contexts"] if x["id"]==cid),g["contexts"][0]);im=screen_preview(rom,c)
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

@app.get("/api/rom/stage_values/<ident>")
def rom_stage_values(ident):
    s=STAGES.get(ident)
    if s is None: raise ValueError("Terrain inconnu")
    rom=ACTIVE_ROM["rom"]
    off=16+int(s["palettes"]["prg_offset_hex"],16)
    pal=[f"{b:02x}" for b in rom[off:off+16]]
    # name: best-effort from known name occurrences
    name=s["name"]["original"]
    # try to read map_label or direct name bytes from ROM if present
    try:
        for o in s["name"].get("occurrences",[]):
            if o.get("context")=="map_label":
                # can't easily reverse glyph map; skip
                pass
            elif "prg_offset_hex" in o and "max_bytes" in o:
                poff=16+int(o["prg_offset_hex"],16); n=o["max_bytes"]
                raw=rom[poff:poff+n]
                # decode simple A-Z space encoding used by names
                chars=[]
                ok=True
                for b in raw:
                    if b==63: chars.append(' ')
                    elif 0<=b<=25: chars.append(chr(65+b))
                    else: ok=False; break
                if ok and chars:
                    name=''.join(chars).rstrip()
                    break
    except Exception:
        pass
    return jsonify(id=ident, palette=pal, name=name, sha=ACTIVE_ROM["sha"], is_original=ACTIVE_ROM["sha"]==SHA)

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
        im=screen_preview(rom,c)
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
@app.get("/api/sprites/catalog")
def sprites_catalog():
    usage=bank_usage()
    banks=[]
    chr_data=ORIGINAL[HEADER["chr_file_offset"]:HEADER["chr_file_offset"]+HEADER["chr_size_bytes"]]
    for b in range(128):
        labels=usage.get(str(b),[])
        role="empty" if not any(chr_data[b*1024:(b+1)*1024]) else ("sprite" if any("/ sprites" in x for x in labels) else ("shared" if any("/ fond" in x for x in labels) and any("/ sprites" in x for x in labels) else ("background" if any("/ fond" in x for x in labels) or any("écran" in x for x in labels) else "other")))
        banks.append({"bank":b,"role":role,"labels":labels})
    return jsonify(banks=banks,palette=PALETTE)

@app.get("/api/sprite/preview/<int:bank>")
def sprite_preview(bank):
    if not 0<=bank<128:raise ValueError("Banque CHR hors limites")
    pal=request.args.get("pal","0F,30,16,0F").split(",")
    if len(pal)!=4:raise ValueError("Palette 4 couleurs requise")
    p=[int(x,16)&63 for x in pal]
    im=Image.new("RGB",(64,64))
    off=HEADER["chr_file_offset"]+bank*1024
    rgb=colors()
    for t in range(64):
        tile=Image.new("RGB",(8,8))
        tile.putdata([rgb[p[k]&63] for k in decode_tile(ORIGINAL[off+t*16:off+t*16+16])])
        im.paste(tile,(t%8*8,t//8*8))
    return png_response(im)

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
    prg=ORIGINAL[16:16+HEADER["prg_size_bytes"]]
    banks=[]
    for b in range(16):
        chunk=prg[b*8192:(b+1)*8192]
        nz=sum(1 for x in chunk if x!=0)
        banks.append({"bank":b,"role":roles.get(b,""),"size":8192,"used_bytes":nz,"audio":b in (0,1),"editable_expert":True})
    return jsonify(banks=banks,sha=SHA)

@app.get("/api/prg/bank/<int:bank>")
def prg_bank_export(bank):
    n=HEADER["prg_size_bytes"]//8192
    if not 0<=bank<n:raise ValueError("Banque PRG hors limites")
    data=ORIGINAL[16+bank*8192:16+(bank+1)*8192]
    return jsonify(bank=bank,size=len(data),hex=data.hex())

@app.get("/api/decor/decompose/<stage_id>")
def decor_decompose(stage_id):
    s=STAGES.get(stage_id)
    if s is None:raise ValueError("Terrain inconnu")
    nt=bytearray(2048);root=True
    for c in s["nametable"]["streams"]:
        if root:
            dst=int(c["ppu_offset_hex"],16)
            plain,_=decode_stream(ORIGINAL[16:131088],int(c["cpu_pointer_hex"],16),[2,3,14,15],dst)
            nt[dst-0x2000:dst-0x2000+len(plain)]=plain
        root=bytes.fromhex(c["chain_hex"])[2]==0
    return jsonify(stage=s["id"],name=s["name"]["original"],banks=s["chr_banks"]["background_1k_banks"],palette=s["palettes"]["original_16_bytes_hex"],editable_indices=s["palettes"]["editable_indices"],editable_cells=s["nametable"]["editable_cells"],nametable_hex=bytes(nt).hex(),streams=[{"ppu_offset_hex":c["ppu_offset_hex"],"prg_offset_hex":c["prg_offset_hex"],"cpu_pointer_hex":c["cpu_pointer_hex"],"exclusive":c["exclusive"],"length":len(bytes.fromhex(c["decoded_hex"]))} for c in s["nametable"]["streams"]])

if __name__=="__main__":
    port=int(os.getenv("SPIKE_WEB_PORT","8766"))
    print(f"Éditeur local Super Spike : http://127.0.0.1:{port} (ROM source vérifiée)")
    try:app.run(host="127.0.0.1",port=port,debug=False,threaded=False)
    except PermissionError as e:raise SystemExit("Le système interdit l'ouverture du port local. Lance ./launch_editor.sh dans ton terminal CachyOS normal, hors sandbox.") from e
