"""Verified packet decoder for the stage loader at CPU $8419 (PRG bank 2).
00 lo hi ends (hi=0) or chains to CPU address. 01..3F repeats a byte;
41..7F literals; 81..BF repeated runs; C1..FF repeated literal blocks.
"""
from dataclasses import dataclass
@dataclass
class Packet:
    cpu:int
    prg:int
    raw:bytes
    output:bytes
    dest:int

def decode_stream(prg,ptr,banks,dest=0):
    def offset(a):
        if not 0x8000<=a<=0xffff:raise ValueError(f"Pointer outside PRG: {a:04x}")
        return banks[(a-0x8000)//8192]*8192+(a&8191)
    seen=set(); packets=[]; out=bytearray()
    while True:
        if ptr in seen:raise ValueError("RLE pointer loop")
        seen.add(ptr);base=ptr; y=0
        def nextbyte():
            nonlocal y
            if y>=256:raise ValueError("RLE crosses indexed Y limit")
            b=prg[offset(base+y)];y+=1;return b
        while True:
            a=base+y;op=nextbyte()
            if not op:
                lo,hi=nextbyte(),nextbyte();raw=bytes([0,lo,hi])
                packets.append(Packet(a,offset(a),raw,b"",dest+len(out)))
                if not hi:return bytes(out),packets
                ptr=lo+256*hi;break
            n=op&63
            # Zero X or repeat count would wrap on the 6502; not used in proven stage data.
            if not n:raise ValueError(f"Unsupported zero-length op at {a:04x}")
            kind=op>>6
            if kind==0:
                b=nextbyte();raw=bytes([op,b]);plain=bytes([b])*n
            elif kind==1:
                v=bytes(nextbyte() for _ in range(n));raw=bytes([op])+v;plain=v
            elif kind==2:
                r,b=nextbyte(),nextbyte()
                if not r:raise ValueError("Zero repeat")
                raw=bytes([op,r,b]);plain=bytes([b])*(n*r)
            else:
                r=nextbyte()
                if not r:raise ValueError("Zero repeat")
                v=bytes(nextbyte() for _ in range(n));raw=bytes([op,r])+v;plain=v*r
            packets.append(Packet(a,offset(a),raw,plain,dest+len(out)))
            out.extend(plain)
            if len(out)>16384:raise ValueError("Runaway stream")

def encode_like(raw,plain):
    """Re-encode decoded pixels/tiles with identical packet shape, or reject."""
    n=raw[0]&63; kind=raw[0]>>6
    if raw[0]==0:
        if plain:raise ValueError("Chain cannot have output")
        return raw
    if kind==0:
        if len(plain)!=n or len(set(plain))!=1:raise ValueError("Repeat packet must remain uniform")
        return bytes([raw[0],plain[0]])
    if kind==1:
        if len(plain)!=n:raise ValueError("Literal packet length")
        return bytes([raw[0]])+plain
    r=raw[1]
    if len(plain)!=n*r:raise ValueError("Repeated packet length")
    if kind==2:
        if len(set(plain))!=1:raise ValueError("Repeated run must remain uniform")
        return bytes([raw[0],r,plain[0]])
    if plain[:n]*r!=plain:raise ValueError("Repeated block must remain periodic")
    return bytes([raw[0],r])+plain[:n]

def chunks_from_packets(packets):
    chunks=[]; current=[]
    for p in packets:
        if p.output:current.append(p);continue
        assert current
        raw=b"".join(x.raw for x in current)
        assert all(x.prg+len(x.raw)==y.prg for x,y in zip(current,current[1:]))
        plain=b"".join(x.output for x in current)
        assert b"".join(encode_like(x.raw,x.output) for x in current)==raw
        chunks.append({"prg_offset_hex":hex(current[0].prg),"cpu_pointer_hex":hex(current[0].cpu),"ppu_offset_hex":hex(current[0].dest),"encoded_hex":raw.hex(),"decoded_hex":plain.hex(),"chain_hex":p.raw.hex(),"packet_shapes":[{"raw_hex":x.raw.hex(),"decoded_len":len(x.output)} for x in current]})
        current=[]
    assert not current
    return chunks

def encode_chunk(chunk,plain):
    from team_codec import encode_exact
    old=bytes.fromhex(chunk["decoded_hex"]);raw=bytes.fromhex(chunk["encoded_hex"])
    if len(plain)!=len(old):raise ValueError("Decoded chunk size changed")
    at=0;parts=[]
    try:
        for p in chunk["packet_shapes"]:
            n=p["decoded_len"]; parts.append(encode_like(bytes.fromhex(p["raw_hex"]),plain[at:at+n]));at+=n
        new=b"".join(parts)
        assert len(new)==len(raw)
        return new
    except ValueError:
        try:return encode_exact(plain,len(raw))
        except (ValueError,RecursionError):return encode_exact_extended(plain,len(raw))

def encode_exact_extended(data,size):
    """Deterministic exact-length encoder for all four verified 6502 packet forms.
    A bitset DP records attainable encoded lengths for every suffix. It avoids
    relocalization and can exploit repeated rows/blocks in imported artwork.
    """
    from math import isqrt
    n=len(data)
    if not 0<=size<=253:raise ValueError("Budget d'un segment RLE hors Y")
    factors={}
    for l in range(2,n+1):
        for k in range(1,min(63,l)+1):
            if l%k==0 and 2<=l//k<=255:
                factors[l]=(k,l//k);break
    def options(i):
        remain=n-i
        for k in range(1,min(63,remain)+1):yield i+k,k+1,bytes([0x40+k])+data[i:i+k]
        run=1
        while i+run<n and data[i+run]==data[i]:run+=1
        for k in range(1,min(63,run)+1):yield i+k,2,bytes([k,data[i]])
        for l in range(64,run+1):
            if l in factors:
                k,r=factors[l];yield i+l,3,bytes([0x80+k,r,data[i]])
        # Short extended uniform runs provide additional exact-size options.
        for l in range(2,min(63,run)+1):
            k,r=factors[l];yield i+l,3,bytes([0x80+k,r,data[i]])
        for k in range(2,min(63,remain//2)+1):
            pattern=data[i:i+k]
            if len(set(pattern))==1:continue
            r=2
            while r<=255 and i+r*k<=n and data[i+(r-1)*k:i+r*k]==pattern:
                yield i+r*k,k+2,bytes([0xc0+k,r])+pattern
                r+=1
    mask=(1<<(size+1))-1;possible=[0]*(n+1);possible[n]=1
    for i in range(n-1,-1,-1):
        bits=0
        for end,cost,_ in options(i):
            if cost<=size:bits|=(possible[end]<<cost)&mask
        possible[i]=bits
    if not (possible[0]>>size)&1:raise ValueError(f"Budget RLE étendu : {size} octets ne suffisent pas")
    i=0;left=size;parts=[]
    while i<n:
        choices=[(end,cost,b) for end,cost,b in options(i) if cost<=left and (possible[end]>>(left-cost))&1]
        end,cost,b=min(choices,key=lambda z:(z[1],-(z[0]-i),z[2]))
        parts.append(b);i=end;left-=cost
    assert left==0
    return b"".join(parts)
