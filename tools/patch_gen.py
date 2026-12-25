"""Strict diff report and verified IPS fallback, no changes outside declared spans."""
from common import *
def diff(original,patched,rules):
    allow_chr_exp=any(r.get("category")=="chr_expansion_mmc3" for r in rules)
    if len(patched)!=len(original):
        if not (allow_chr_exp and len(patched)==len(original)+131072):
            raise ValueError("ROM length changed")
    permitted={}
    for rule in rules:
        for i in range(rule["start"],rule["end"]):
            if i in permitted: raise ValueError("Règles d'édition superposées")
            permitted[i]=rule
    changed=[i for i,(a,b) in enumerate(zip(original,patched)) if a!=b]
    if len(patched)>len(original):
        changed.extend(i for i in range(len(original),len(patched)) if patched[i]!=0)
        # Ensure IPS extends file length to full 256 KiB CHR even if final banks are zero
        if len(patched)-1 not in changed:
            changed.append(len(patched)-1)
    h=parse_ines(original); ranges=[]
    for i in changed:
        if i not in permitted: raise ValueError(f"Modification interdite 0x{i:X}")
        rule=permitted[i]; region="prg" if h["prg_file_offset"]<=i<h["chr_file_offset"] else "chr" if i>=h["chr_file_offset"] else "header"
        if region=="header" and rule.get("category")!="chr_expansion_mmc3": raise ValueError("Modification d'en-tête interdite")
        if ranges and i==ranges[-1]["end"]+1 and rule==ranges[-1]["rule"]:ranges[-1]["end"]=i
        else:ranges.append({"start":i,"end":i,"rule":rule,"region":region})
    result={"original_sha256":sha256(original),"patched_sha256":sha256(patched),"total_bytes_changed":len(changed),"code_logic_untouched_verified":not any(r.get("category") in ("stage_engine_mmc3","chr_expansion_mmc3") for r in rules),"verification_scope":"Diff limité aux fenêtres PRG/CHR déclarées et vérifiées.","modified_ranges":[{"region":r["region"],"file_offset_start_hex":hex(r["start"]),"file_offset_end_hex":hex(r["end"]),"length_bytes":r["end"]-r["start"]+1,"category":r["rule"]["category"],"source_rule":r["rule"]["source_rule"]} for r in ranges]}
    return result
def ips(original,patched,report):
    out=bytearray(b"PATCH")
    for r in report["modified_ranges"]:
        a=int(r["file_offset_start_hex"],16); end=int(r["file_offset_end_hex"],16)+1
        while a<end:
            n=min(65535,end-a)
            if a==0x454f46: raise ValueError("IPS offset collision EOF")
            out.extend(a.to_bytes(3,"big")+n.to_bytes(2,"big")+patched[a:a+n]);a+=n
    out.extend(b"EOF")
    return bytes(out)
def apply_ips(original,patch):
    assert patch[:5]==b"PATCH"
    d=bytearray(original);i=5
    while patch[i:i+3]!=b"EOF":
        a=int.from_bytes(patch[i:i+3],"big");n=int.from_bytes(patch[i+3:i+5],"big");i+=5
        assert n and i+n<=len(patch)
        if a+n>len(d): d.extend(bytes(a+n-len(d)))
        d[a:a+n]=patch[i:i+n];i+=n
    assert i+3==len(patch)
    return bytes(d)
