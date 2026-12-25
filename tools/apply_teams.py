"""Edit only verified fixed-size packet windows (never relocation, never executable code)."""
from common import *
from team_codec import encode_exact,decode
from inventory_teams import FONT,word_tiles
def apply(original, config_path):
    cfg=json.loads(Path(config_path).read_text())
    layout=json.loads((ROOT/"workspace/team_layout.json").read_text())
    h=validate_source(original); assert sha256(original)==layout["source_sha256"]==cfg["source_sha256"]
    if cfg["schema_version"]!="1.0": raise ValueError("Schema non supporté")
    # Only the explicit editable fields may differ from the proved layout.
    import copy
    check=copy.deepcopy(cfg)
    for t in check["teams"]:
        t["new_display_name"]=t["original_display_name"]
        for o in t["occurrences"]:o["new_text"]=o["original_text"]
    for a in check["affiliations"]:
        a["new_text"]=a["original_text"];a["new_abbreviation"]=a["original_abbreviation"]
    if check!=layout:raise ValueError("Métadonnées modifiées: seuls new_display_name et new_text sont éditables")
    data=bytearray(original); rules=[]
    def write(off,old,new,source):
        a=h["prg_file_offset"]+off
        if original[a:a+len(old)]!=old or len(old)!=len(new): raise ValueError(f"Ancre/longueur invalide: {source}")
        if off//8192!=(off+len(old)-1)//8192: raise ValueError("Fenêtre inter-banque")
        if old!=new:
            data[a:a+len(old)]=new;rules.append({"start":a,"end":a+len(old),"category":"team_text","source_rule":source})
    def indexed(xs):
        if len({x["id"] for x in xs})!=len(xs):raise ValueError("Identifiants répétés")
        return {x["id"]:x for x in xs}
    current=indexed(cfg["teams"]); proven=indexed(layout["teams"])
    if current.keys()!=proven.keys():raise ValueError("Liste d'équipes modifiée")
    aliases={}
    for id,t in proven.items():
        user=current[id]; occs=t["occurrences"]
        if len(user["occurrences"])!=len(occs):raise ValueError(f"{id}: occurrences modifiées")
        renamed=user["new_display_name"]!=t["original_display_name"]
        if not occs:
            if renamed:aliases[t["affiliation_id"]]=user["new_display_name"]
            continue
        count=sum(o["context"]!="victory" for o in occs)
        names=user["new_display_name"].split(" / ") if count==2 else [user["new_display_name"]]
        if len(names)!=count:raise ValueError(f"{id}: séparateur ' / ' obligatoire")
        for i,(o,u) in enumerate(zip(occs,user["occurrences"])):
            new=u["new_text"]
            if o["context"]=="victory":
                if new==o["original_text"]:continue
                if not isinstance(new,str) or not new.strip() or len(new)>3 or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ " for c in new):raise ValueError(f"{id}: abréviation 1 à 3 lettres A-Z")
                old=bytes.fromhex(o["original_encoded_hex"]);enc=bytes(0x5b if c==" " else ord(c) for c in new.ljust(3))
                write(int(o["prg_offset_hex"],16),old,enc,f"teams.json:{id}:victory")
                continue
            if renamed:
                if new not in (o["original_text"],names[i]):raise ValueError(f"{id}: valeurs contradictoires")
                new=names[i]
            if new==o["original_text"]: continue
            if not isinstance(new,str) or not new.strip():raise ValueError(f"{id}: nom vide")
            w=o["window"]; old=bytes.fromhex(w["original_encoded_hex"]); plain=bytearray(decode(old))
            # Exact raw window was proven against actual VRAM.
            proof=(ROOT/w["proof_trace"]).read_bytes(); dst=int(w["ppu_offset_hex"],16)
            if bytes(plain)!=proof[dst:dst+len(plain)]:raise ValueError("Preuve VRAM incohérente")
            if o["storage_type"]=="prg_text":
                if len(new)>o["max_bytes"] or any(c not in FONT for c in new):raise ValueError(f"{id}: A-Z/espace, max {o['max_bytes']} caractères")
                at=o["field_offset"]; n=o["field_length"]
                plain[at:at+n]=bytes(FONT[c] for c in new.ljust(n))
            else:
                if any(c not in o["allowed_characters"] for c in new):raise ValueError(f"{id}: glyphes disponibles: {o['allowed_characters']}")
                blank=int(o["pad_byte_hex"],16); rows=word_tiles(new,blank); n=o["max_tile_columns"]
                if len(rows[0])>n:raise ValueError(f"{id}: {len(rows[0])} colonnes > {n} disponibles")
                for at,row in zip(o["row_offsets"],rows):plain[at:at+n]=row+bytes([blank])*(n-len(row))
            encoded=encode_exact(bytes(plain),len(old))
            write(int(w["prg_offset_hex"],16),old,encoded,f"teams.json:{id}:{i}")
    current=indexed(cfg["affiliations"]); proven=indexed(layout["affiliations"])
    if current.keys()!=proven.keys():raise ValueError("Liste d'affiliations modifiée")
    for id,o in proven.items():
        new=current[id]["new_text"]; abbr=current[id]["new_abbreviation"]
        if id in aliases:
            if new not in (o["original_text"],aliases[id]):raise ValueError(f"{id}: valeurs d'affiliation contradictoires")
            new=aliases[id]
        if new!=o["original_text"]:
            if not o["selectable_verified"]:raise ValueError(f"{id}: sélection non confirmée, modification refusée")
            if not isinstance(new,str) or not new.strip() or len(new)>14 or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ " for c in new):raise ValueError(f"{id}: A-Z/espace, 14 caractères maximum")
            enc=bytes(0x48 if c==" " else 0xc0+ord(c)-65 for c in new.ljust(14))+b"\xff"
            write(int(o["prg_offset_hex"],16),bytes.fromhex(o["original_hex"]),enc,f"teams.json:{id}")
        if abbr!=o["original_abbreviation"]:
            if not o["selectable_verified"]:raise ValueError(f"{id}: sélection non confirmée, modification refusée")
            if not isinstance(abbr,str) or len(abbr)!=2 or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" for c in abbr):raise ValueError(f"{id}: abréviation exactement 2 lettres A-Z")
            write(int(o["abbreviation_prg_offset_hex"],16),bytes.fromhex(o["abbreviation_original_hex"]),abbr.encode("ascii")+b"[",f"teams.json:{id}:victory")
    return bytes(data),rules
