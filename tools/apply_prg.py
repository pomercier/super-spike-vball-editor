"""Expert PRG raw patching: same-size byte replacements only, no pointers moved."""
from common import *

def apply_prg(original, base, changes, advanced=False):
    if changes and not advanced:
        raise ValueError("Activer le mode expert pour modifier les banques PRG (musique/sons/code)")
    h = validate_source(original)
    out = bytearray(base)
    rules = []
    if not isinstance(changes, dict):
        raise ValueError("Modifications PRG invalides")
    prg_start = 16
    prg_end = prg_start + h["prg_size_bytes"]
    for key, value in changes.items():
        # key: "bank:<n>" for full bank, or "offset:<hex>" for a raw range
        if not isinstance(key, str):
            raise ValueError("Clé PRG invalide")
        if key.startswith("bank:"):
            try:
                b = int(key.split(":", 1)[1])
            except Exception as e:
                raise ValueError("Banque PRG invalide") from e
            if not (0 <= b < h["prg_size_bytes"] // 8192):
                raise ValueError("Banque PRG hors limites")
            a = prg_start + b * 8192
            ln = 8192
            label = f"prg_bank:{b}"
        elif key.startswith("offset:"):
            try:
                a = prg_start + int(key.split(":", 1)[1], 16)
            except Exception as e:
                raise ValueError("Offset PRG invalide") from e
            ln = None
            label = f"prg_offset:{key.split(':',1)[1]}"
        else:
            raise ValueError("Clé PRG invalide (bank:<n> ou offset:<hex>)")
        if isinstance(value, str):
            try:
                new = bytes.fromhex(value)
            except Exception as e:
                raise ValueError("Données PRG hex invalides") from e
        elif isinstance(value, list):
            new = bytes(int(x) & 255 for x in value)
        else:
            raise ValueError("Valeur PRG invalide")
        if ln is None:
            ln = len(new)
        if len(new) != ln:
            raise ValueError("Taille PRG invalide: remplacement de même taille requis")
        if not (prg_start <= a and a + ln <= prg_end):
            raise ValueError("Plage PRG hors limites")
        old = original[a:a + ln]
        if new == old:
            continue
        if out[a:a + ln] != old:
            raise ValueError(f"Conflit PRG: {label} déjà modifié")
        out[a:a + ln] = new
        rules.append({"start": a, "end": a + ln, "category": "prg_expert", "source_rule": label})
    return bytes(out), rules
