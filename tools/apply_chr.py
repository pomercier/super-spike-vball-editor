"""Expert CHR-ROM only: all 8192 tiles addressable, no PRG/code writes."""
from common import *
def apply_chr(original,base,changes,advanced=False):
    if changes and not advanced:raise ValueError("Activer le mode CHR expert (les tuiles partagées peuvent affecter plusieurs écrans)")
    h=validate_source(original);out=bytearray(base);rules=[]
    if not isinstance(changes,dict):raise ValueError("Modifications CHR invalides")
    for key,value in changes.items():
        try:t=int(key)
        except Exception as e:raise ValueError("Indice de tuile invalide") from e
        if str(t)!=key or not 0<=t<h["chr_size_bytes"]//16:raise ValueError("Tuile hors CHR-ROM")
        if isinstance(value,str):
            try:new=bytes.fromhex(value)
            except Exception as e:raise ValueError("Tuile hex invalide") from e
        else:new=encode_tile(value)
        if len(new)!=16:raise ValueError("Tuile CHR doit contenir 16 octets")
        a=h["chr_file_offset"]+16*t;old=original[a:a+16]
        if new==old:continue
        if out[a:a+16]!=old:raise ValueError(f"Conflit : tuile CHR {t} déjà modifiée par un autre éditeur")
        out[a:a+16]=new;rules.append({"start":a,"end":a+16,"category":"chr_expert","source_rule":f"chr:{t}"})
    return bytes(out),rules
