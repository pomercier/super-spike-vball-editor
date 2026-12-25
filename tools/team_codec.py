"""Verified local subset of the game's tile-stream format.
Only short repeats (01..3F) and literals (41..7F) are used here.
No expansion or relocation; all packet windows retain both encoded and decoded length.
"""
from functools import lru_cache
def decode(raw):
    out=bytearray(); i=0
    while i<len(raw):
        op=raw[i]; i+=1
        if 1<=op<=63:
            if i>=len(raw): raise ValueError("Truncated run")
            out.extend([raw[i]]*op); i+=1
        elif 65<=op<=127:
            n=op-64
            if i+n>len(raw): raise ValueError("Truncated literal")
            out.extend(raw[i:i+n]); i+=n
        else: raise ValueError(f"Unsupported stream opcode {op:02X}")
    return bytes(out)
def encode_exact(raw, size):
    @lru_cache(None)
    def rec(i, left):
        if i==len(raw): return b"" if left==0 else None
        if left<2 or left>2*(len(raw)-i): return None
        runs=1
        while i+runs<len(raw) and runs<63 and raw[i+runs]==raw[i]: runs+=1
        for n in range(runs,0,-1):
            tail=rec(i+n,left-2)
            if tail is not None: return bytes([n,raw[i]])+tail
        for n in range(min(63,len(raw)-i,left-1),0,-1):
            tail=rec(i+n,left-1-n)
            if tail is not None:return bytes([64+n])+raw[i:i+n]+tail
        return None
    out=rec(0,size)
    if out is None: raise ValueError(f"Les données ne tiennent pas exactement dans la fenêtre de {size} octets")
    assert len(out)==size and decode(out)==raw
    return out
