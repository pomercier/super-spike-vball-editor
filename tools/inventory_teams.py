"""Generate the immutable layout from raw ROM plus recorded FCEUX VRAM snapshots."""
from common import *
from team_codec import decode
import string
P=(ROOT/"workspace/prg.bin").read_bytes()
source=SOURCE.read_bytes()
FONT={c:0x60+i for i,c in enumerate(string.ascii_uppercase)}; FONT[" "]=0xff
# All big glyphs below are reconstructed from the two observed nametable rows
# of the named opponent intros. Each item is top/bottom, variable tile width.
G={
"A":("e0 e1","f0 f1"),"B":("c0 c1","d0 d1"),"C":("c6 c7","d6 d7"),
"E":("c0 ce","d0 de"),"I":("cf","df"),"J":("9f c8","f4 ca"),
"L":("f8 9f","da f9"),"M":("c2 c3","d2 d3"),"N":("c4 c5","d4 d5"),
"O":("c6 cb","d6 ca"),"P":("c0 c9","db d9"),"R":("c0 c1","db d8"),
"S":("ec ed","fc fd"),"T":("ee ef","fe ff"),"U":("f8 c8","d6 ca"),
"V":("e2 e3","f2 f3"),"X":("e6 e7","f6 f7"),"Y":("e8 e9","fe ff"),
"Z":("ea eb","fa fb")," ":("9f 9f","9f 9f")
}
def vram(tag): return (ROOT/f"workspace/traces/{tag}_vram.bin").read_bytes()
def word_tiles(word,blank):
    def row(i):return bytes(blank if b==0x9f else b for c in word for b in bytes.fromhex(G[c][i]))
    return row(0),row(1)
def window(start,end,trace,base):
    raw=P[start:end]; plain=decode(raw); v=vram(trace)
    hits=[i for i in range(base,base+960-len(plain)+1) if v[i:i+len(plain)]==plain]
    if len(hits)!=1: raise ValueError(f"Unproven window {start:x} trace={trace} hits={hits}")
    return {"prg_offset_hex":hex(start),"original_encoded_hex":raw.hex(),"uncompressed_hex":plain.hex(),"ppu_offset_hex":hex(hits[0]),"encoded_bytes":len(raw),"proof_trace":f"workspace/traces/{trace}_vram.bin"}
def occ_player(name,start,end,idx,role):
    trace=f"team_scan_t{idx}"
    w=window(start,end,trace,0x2400)
    plain=bytes.fromhex(w["uncompressed_hex"]); encoded=bytes(FONT[c] for c in name)
    at=plain.find(encoded); assert at>=0 and plain.count(encoded)==1
    return {"context":"select_screen","role":role,"storage_type":"prg_text","font_table":"menu","pointer_offset_hex":None,"max_bytes":len(name),"terminator_hex":None,"pad_byte_hex":"0xff","original_text":name,"new_text":name,"field_offset":at,"field_length":len(name),"window":w,**{"prg_offset_hex":hex(start)}}
def occ_world(name,start,end,idx,col,width,blank):
    trace=f"opponent_{idx}_intro"; w=window(start,end,trace,0x2000)
    plain=bytes.fromhex(w["uncompressed_hex"]); base=int(w["ppu_offset_hex"],16)
    rows=[0x2000+22*32+col-base,0x2000+23*32+col-base]
    expected=word_tiles(name,blank)
    assert len(expected[0])==width and len(expected[1])==width, (name,width,expected)
    assert all(plain[at:at+width]==r for at,r in zip(rows,expected)), (name,rows,expected,[plain[a:a+width].hex() for a in rows])
    # Confirm font tile bytes identical to the source glyph screen wherever used.
    v=vram(trace); origin=vram("opponent_5_intro")
    valid_chars=[]
    for ch,pair in G.items():
        tiles=bytes.fromhex(pair[0]+" "+pair[1])
        if all(v[(blank if t==0x9f else t)*16:(blank if t==0x9f else t)*16+16]==origin[t*16:t*16+16] for t in tiles):valid_chars.append(ch)
    assert all(c in valid_chars for c in name)
    return {"context":"prematch","storage_type":"chr_tiles","storage_detail":"Indices des glyphes CHR existants, dans un flux PRG RLE; aucune tuile CHR modifiée.","font_table":"world_big","pointer_offset_hex":None,"max_bytes":w["encoded_bytes"],"max_tile_columns":width,"char_limit_note":"La largeur varie selon la lettre; la taille RLE doit rester identique.","allowed_characters":"".join(valid_chars),"row_offsets":rows,"pad_byte_hex":hex(blank),"terminator_hex":None,"original_text":name,"new_text":name,"prg_offset_hex":hex(start),"window":w}
def entry(id,cat,name,occs,**extras):
    return {"id":id,"category":cat,"hidden":False,"original_display_name":name,"new_display_name":name,"occurrences":occs,"chr_assets":{"portrait_banks":[],"flag_banks":[]} ,**extras}
def main():
    tables={"menu":"workspace/font.tbl","world_big":"workspace/world_font.json","state":"workspace/state_font.tbl","victory_ascii":"workspace/victory_font.tbl"}
    (ROOT/"workspace/font.tbl").write_text("".join(f"{b:02X}={c}\n" for c,b in FONT.items()))
    (ROOT/"workspace/state_font.tbl").write_text("".join(f"{0xc0+i:02X}={c}\n" for i,c in enumerate(string.ascii_uppercase))+"48= \n")
    (ROOT/"workspace/victory_font.tbl").write_text("".join(f"{ord(c):02X}={c}\n" for c in string.ascii_uppercase)+"5B= \n")
    dump_json(ROOT/"workspace/world_font.json",{"format":"two tile rows","glyphs":G,"proof":"opponent_5..11 VRAM nametables and identical active font tile bytes"})
    teams=[]
    for idx,(a,b,s1,e1,s2,e2) in enumerate([
      ("GEORGE","MURPHY",0x71e9,0x71f4,0x71f4,0x7206),
      ("AL","JOHN",0x73b9,0x73c0,0x73c0,0x73d0),
      ("BILLY","JIMMY",0x753c,0x7547,0x7547,0x7559),
      ("ED","MICHAEL",0x76d4,0x76db,0x76db,0x76ee)]):
        e=entry(f"playable_{idx+1}","playable",a+" / "+b,[occ_player(a,s1,e1,idx,"name"),occ_player(b,s2,e2,idx,"partner")],reference_png=f"build/screenshots/team_scan/t{idx}.png")
        # Match full active 1K PPU windows to raw CHR, then select portrait interior banks.
        v=vram(f"team_scan_t{idx}"); chr_=source[131088:]; banks=[52,53,54,55] if idx<2 else [56,57,58,59]
        assert all(v[j*1024:(j+1)*1024]==chr_[k*1024:(k+1)*1024] for j,k in enumerate(banks))
        e["chr_assets"]["portrait_banks"]=banks[:2] if idx%2==0 else banks[2:]
        e["chr_assets"]["font_banks"]=[banks[1]]
        teams.append(e)
    for i,(state,city) in enumerate(zip(["FLORIDA","NEW HAMPSHIRE","ILLINOIS","TEXAS","HAWAII"],["DAYTONA","NEW YORK","CHICAGO","LAS VEGAS","LOS ANGELES"])):
        idx=P[0x15901+i]; a=0x1dd59+3*idx; abbr=P[a:a+3].decode("ascii").rstrip("[")
        ram=(ROOT/f"workspace/traces/opponent_{i}_match_ram.bin").read_bytes()
        assert ram[0x54]==i and ram[0x80]==idx
        teams.append(entry(f"circuit_{i+1}","circuit",state,[],stage_index=i,stage_location=city,affiliation_id=f"state_{idx+1:02d}",original_abbreviation=abbr,notes="Affiliation d'adversaire confirmée en RAM $80 et table PRG 0x15901. L'édition du nom d'équipe agit sur l'affiliation partagée; le nom de ville relève de la phase 2.",reference_png=f"build/screenshots/opponent_{i}/intro.png"))
    for name,idx,start,end,col,width,blank in [
      ("JAPAN",5,0x67b6,0x67da,14,10,0x9f),
      ("ITALY",6,0x6c02,0x6c27,15,9,0x9f),
      ("AUSTRALIA",7,0x68cf,0x6902,10,17,0x9f),
      ("MEXICO",8,0x6af3,0x6b17,13,11,0x9f),
      ("BRAZIL",9,0x69fb,0x6a1e,13,11,0x9f),
      ("US NAVY",10,0x6d15,0x6d44,12,14,0xaf),
      ("USSR",11,0x6e5a,0x6e7b,15,8,0xaf)]:
        n=P[0x15901+idx]; a=0x1dd59+3*n; enc=P[a:a+3]; abbr=enc.decode("ascii")
        ram=(ROOT/f"workspace/traces/opponent_{idx}_match_ram.bin").read_bytes()
        assert ram[0x54]==idx and ram[0x80]==n and set(abbr)<=set(string.ascii_uppercase)
        victory={"context":"victory","storage_type":"prg_text","storage_detail":"3 codes ASCII et pad 5B, routine E145: LDA $DD59,Y / SBC #$41, sprites OAM.","font_table":"victory_ascii","prg_offset_hex":hex(a),"max_bytes":3,"terminator_hex":None,"pad_byte_hex":"0x5b","pointer_offset_hex":None,"original_text":abbr,"new_text":abbr,"original_encoded_hex":enc.hex(),"proof_trace":f"workspace/traces/opponent_{idx}_match_ram.bin","affiliation_index":n}
        e=entry(f"opponent_{idx}","world_cup",name,[occ_world(name,start,end,idx,col,width,blank),victory],stage_index=idx,special_match=idx>=10,reference_png=f"build/screenshots/opponent_{idx}/intro.png")
        v=vram(f"opponent_{idx}_intro");chr_=source[131088:];banks=[32+2*(idx-5),33+2*(idx-5),46 if idx<10 else 48,47 if idx<10 else 49]
        assert all(v[j*1024:(j+1)*1024]==chr_[k*1024:(k+1)*1024] for j,k in enumerate(banks))
        e["chr_assets"]["illustration_banks"]=banks[:2];e["chr_assets"]["font_banks"]=banks[2:]
        if name=="USSR":e["decorative_label_note"]="U.S.S.R. sur la bannière du terrain (graphisme); traitement distinct reporté à la phase 2."
        teams.append(e)
    aff=[]
    # Fixed 15-byte records (14 letter/space tiles plus FF terminator).
    for i in range(50):
        off=0x1d630+15*i; row=P[off:off+15]; assert row[-1]==255
        label="".join(" " if x==0x48 else chr(65+x-0xc0) for x in row[:-1]).rstrip()
        assert set(label)<=set(string.ascii_uppercase+" ")
        matches=[f"affiliations_slow_s{j}" for j in range(51) if vram(f"affiliations_slow_s{j}")[0x2000+22*32+12:0x2000+22*32+26]==row[:-1]]
        trace=matches[0] if matches else None
        row_number=22
        if label=="OREGON" and not trace:
            trace="vs_state_states"; row_number=25
            assert vram(trace)[0x2000+25*32+12:0x2000+25*32+26]==row[:-1]
        assert trace,label
        abbr_off=0x1dd59+3*i; abbr=P[abbr_off:abbr_off+3]
        assert abbr[2]==0x5b and set(abbr[:2].decode("ascii"))<=set(string.ascii_uppercase)
        aff.append({"id":f"state_{i+1:02d}","original_text":label,"new_text":label,"max_bytes":14,"prg_offset_hex":hex(off),"original_hex":row.hex(),"proof_trace":trace,"proof_nametable_row":row_number,"selectable_verified":trace is not None,"original_abbreviation":abbr[:2].decode("ascii"),"new_abbreviation":abbr[:2].decode("ascii"),"abbreviation_prg_offset_hex":hex(abbr_off),"abbreviation_original_hex":abbr.hex(),"abbreviation_max_bytes":2,"abbreviation_context":"victory"})
    obj={"schema_version":"1.0","source_sha256":sha256(source),"font_tables":tables,"teams":teams,"affiliations":aff,"exercise":{"stage_index":12,"label":None,"opponent_affiliation_id":"state_32","opponent_affiliation":"NEW YORK","opponent_abbreviation":"NY","notes":"Aucun adversaire nommé à l'introduction; affiliation NY confirmée par RAM $80=31 et table PRG 0x15901. Terrain d’exercice actif (RAM $54=0x0C)","reference_png":"build/screenshots/exercise/match.png"},"audit_notes":["Les quatre duos sont les seuls du cycle CHARACTER SELECT (10 captures).","50 labels d’États en PRG, 50 confirmés à l’écran : 49 lors du cycle 1P, OREGON est l’affiliation 2P par défaut en mode VS (vs_state/states.png).","Les cinq adversaires américains sont FL, NH, IL, TX, HI; association confirmée pour chaque stage via PRG 0x15901 et RAM $80. Les villes sont des lieux de rencontre.","Les deux matchs spéciaux portent les labels US NAVY et USSR; leurs écrans et affiliations ont été validés via sélection RAM $54 avant la lecture de la table des adversaires (PC 97C4).","HUD numérique. La routine E145 lit les 3 codes d'affiliation dans DD59,Y; les 57 abréviations sont recensées. Les écrans résultat CA TEAM, QC TEAM et ESP TEAM ont été confirmés en FCEUX. Les conclusions des circuits américain et mondial ont été atteintes par fixture RAM stage/score et jeu actif: congratulations, aucun nom d’équipe individuel; générique mondial. Les tournois entiers n'ont pas été joués naturellement.","Les décors et marques intégrés en CHR (dont U.S.S.R. sur la bannière du terrain) sont distincts des labels d'équipes et réservés à la phase 2. Aucun CHR modifié."]}
    layout_path=ROOT/"workspace/team_layout.json"; config_path=ROOT/"data/teams.json"
    if config_path.exists() and layout_path.exists():
        previous=json.loads(layout_path.read_text()); current=json.loads(config_path.read_text())
        if current!=previous:
            if obj!=previous:raise ValueError("L'inventaire a changé alors que teams.json contient des modifications : sauvegarde et migration nécessaires")
            print("Inventaire identique ; configuration utilisateur conservée.")
            return
    dump_json(layout_path,obj)
    dump_json(config_path,obj)
    print("Équipes/labels:",len(teams),"Affiliations:",len(aff))
if __name__=="__main__": main()
