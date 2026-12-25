"""Strict iNES reader and NES tile codec. Offsets refer to the complete ROM unless stated."""
from pathlib import Path
import hashlib, json

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "rom/original.nes"
def sha256(data): return hashlib.sha256(data).hexdigest()
def dump_json(path, obj):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False)+"\n")
def parse_ines(data):
    if len(data)<16 or data[:4]!=b"NES\x1a": raise ValueError("En-tête iNES invalide")
    h=data[:16]
    if h[7]&12==8: raise ValueError("NES 2.0 non pris en charge")
    prg=h[4]*16384; chr_=h[5]*8192; trainer=512 if h[6]&4 else 0
    mapper=(h[6]>>4)|(h[7]&240)
    if len(data)!=16+trainer+prg+chr_: raise ValueError("Taille iNES incohérente")
    return {"prg_size_bytes":prg,"chr_size_bytes":chr_,"mapper":mapper,"mirroring":"four_screen" if h[6]&8 else "vertical" if h[6]&1 else "horizontal","has_trainer":bool(trainer),"trainer_size_bytes":trainer,"prg_file_offset":16+trainer,"chr_file_offset":16+trainer+prg}
def decode_tile(tile):
    if len(tile)!=16: raise ValueError("Tuile 2bpp: 16 octets nécessaires")
    return [((tile[y]>>(7-x))&1)|(((tile[y+8]>>(7-x))&1)<<1) for y in range(8) for x in range(8)]
def encode_tile(px):
    if len(px)!=64 or any(not isinstance(i,int) or not 0<=i<=3 for i in px): raise ValueError("Tuile 8x8, indices 0..3 uniquement")
    return bytes(sum(((px[y*8+x]>>plane)&1)<<(7-x) for x in range(8)) for plane in (0,1) for y in range(8))
def validate_source(data):
    h=parse_ines(data)
    if (h["mapper"],h["prg_size_bytes"],h["chr_size_bytes"],h["has_trainer"])!=(4,131072,131072,False):
        raise ValueError("STOP: pas la version autonome MMC3 128K+128K sans trainer")
    return h
