"""Constrained panoramic image importer for the local NES editor.

Fits a user-supplied complete stadium image to the native 392x240 scene.
No ROM expansion, code edits, relocation or unproven CHR allocation. Tile and
RLE constraints are optimized jointly; error is measured on the actual output.
"""
from __future__ import annotations
import math,json
import numpy as np
from PIL import Image, ImageOps, ImageFilter
from common import ROOT,validate_source,decode_tile,encode_tile
from stage_assets import colors,tile_addr,attr_addr,attr_shift,pal_index,stage_image
from stage_codec import encode_chunk,decode_stream
RGB=np.asarray(colors(),dtype=np.float32)
INF=1e14


class RLEBudgetError(ValueError):
    """A chosen layout cannot occupy the stage's original RLE space."""

# Audit: LA palette slot 13 is the green decorative casing. Its observed use
# lies exclusively above y=112; digits and net use different indices.
# Only explicit opt-in for this one decor; never change gameplay palette slots.
CASING={'los_angeles':13}
RUNTIME=json.loads((ROOT/'workspace/panorama_runtime.json').read_text())
LA_AUDIT=json.loads((ROOT/'workspace/la_fidelity_audit.json').read_text())

def fit_target(im,reference,trim=True,crop=None,resampling="pixel",placement="scene"):
    if resampling not in ('pixel','smooth','area','hybrid','crisp'):raise ValueError('Rééchantillonnage panorama invalide')
    if placement not in ('scene','backdrop'):raise ValueError('Placement du décor invalide')
    im=ImageOps.exif_transpose(im).convert('RGBA')
    if type(trim) is not bool:raise ValueError('Option de bordure invalide')
    if crop is not None:
        if not isinstance(crop,list) or len(crop)!=4 or any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=25 for x in crop):raise ValueError('Recadrage : 4 marges en pourcentage (0–25)')
        l,t,r,b=crop;w,h=im.size
        im=im.crop((round(w*l/100),round(h*t/100),w-round(w*r/100),h-round(h*b/100)))
    if trim:
        a=np.asarray(im); pure=(a[:,:,:3].max(axis=2)<18)&(a[:,:,3]>0)
        h,w=pure.shape;l=t=0;r=w;b=h
        while t<h*.45 and b-t>64 and pure[t,:].mean()>.985:t+=1
        while h-b<h*.45 and b-t>64 and pure[b-1,:].mean()>.985:b-=1
        while l<w*.45 and r-l>64 and pure[t:b,l].mean()>.985:l+=1
        while w-r<w*.45 and r-l>64 and pure[t:b,r-1].mean()>.985:r-=1
        dark=(a[:,:,:3].max(axis=2)<32)&(a[:,:,3]>0)
        ch0,cw0=b-t,r-l; t0,b0,l0,r0=t,b,l,r
        while t-t0<ch0*.04 and b-t>2 and dark[t,l:r].mean()>.98:t+=1
        while b0-b<ch0*.04 and b-t>2 and dark[b-1,l:r].mean()>.98:b-=1
        while l-l0<cw0*.04 and r-l>2 and dark[t:b,l].mean()>.98:l+=1
        while r0-r<cw0*.04 and r-l>2 and dark[t:b,r-1].mean()>.98:r-=1
        im=im.crop((l,t,r,b))
    if min(im.size)<1:raise ValueError('Image insuffisante')
    if placement == 'backdrop':
        # Cover the upper strip using a centered crop at native NES resolution.
        # The reference supplies the intended layout below the imported image.
        method = {
            'pixel':Image.Resampling.NEAREST, 'smooth':Image.Resampling.LANCZOS,
            'area':Image.Resampling.BOX, 'hybrid':Image.Resampling.LANCZOS,
            'crisp':Image.Resampling.BICUBIC,
        }[resampling]
        band = ImageOps.fit(im, (392,72), method=method)
        canvas = reference.crop((0,0,392,240)).convert('RGBA')
        canvas.alpha_composite(band)
        return canvas.convert('RGB')
    # Preserve entire panorama; a crop/cover of the upper band is not equivalent.
    if resampling=='hybrid':
        # Keep hard pixel-art silhouettes and fine brick/pipe outlines in
        # the upper landscape. Average highly textured crowd/board pixels.
        a=im.resize((392,240),Image.Resampling.BOX)
        b=im.resize((392,240),Image.Resampling.NEAREST)
        a.paste(b.crop((0,0,392,72)),(0,0));im=a
    elif resampling=='crisp':
        # Mix exact area averages with nearest-source samples according to
        # edge strength. Keep hard thin outlines without amplifying noise.
        a=np.asarray(im.resize((392,240),Image.Resampling.BOX),dtype=np.float32)
        b=np.asarray(im.resize((392,240),Image.Resampling.NEAREST),dtype=np.float32)
        w=np.clip(np.max(np.abs(a[:,:,:3]-b[:,:,:3]),axis=2)/110,.18,.72)
        im=Image.fromarray(np.rint(a*(1-w[:,:,None])+b*w[:,:,None]).astype(np.uint8),'RGBA')
    else:im=im.resize((392,240),{'pixel':Image.Resampling.NEAREST,'smooth':Image.Resampling.LANCZOS,'area':Image.Resampling.BOX}[resampling])
    return Image.alpha_composite(reference.crop((0,0,392,240)).convert('RGBA'),im).convert('RGB')

def overlapping_chunks(s):
    chunks=s['nametable']['streams'];frozen=set()
    for i,c in enumerate(chunks):
        a=int(c['prg_offset_hex'],16);b=a+len(bytes.fromhex(c['encoded_hex']))
        for j,d in enumerate(chunks[:i]):
            x=int(d['prg_offset_hex'],16);y=x+len(bytes.fromhex(d['encoded_hex']))
            if max(a,x)<min(b,y):frozen.update((i,j))
    return frozen

def get_profile(s,expanded=False,preserve_animated=False):
    cells={tuple(x) for x in s['nametable']['editable_cells']}
    quads={tuple(x) for x in s['nametable']['editable_attribute_quadrants']}
    # Optional narrow side strips of LA casing (old mask was a rectangle).
    # Dynamically written cells and the central scoreboard itself stay locked.
    if expanded and s['id']=='los_angeles':
        owned={}
        for c in s['nametable']['streams']:
            if c['exclusive']:
                a=int(c['ppu_offset_hex'],16)-0x2000
                owned.update({k:True for k in range(a,a+len(bytes.fromhex(c['decoded_hex'])))})
        # x=19,30 y=2..7: static palm strips outside panel; no writes in
        # observed actual match after stage load (96FC/9C67/85F9/...).
        cells.update((x,y) for x in (19,30) for y in range(2,8) if tile_addr(x,y) in owned)
        for x in range(0,64,2):
            for y in range(0,30,2):
                if attr_addr(x,y) in owned and all((x+dx,y+dy) in cells for dx in (0,1) for dy in (0,1)):quads.add((x,y))
    # US Navy includes an overlapping physical RLE stream/attribute suffix.
    # Preserve both complete streams; never rewrite an alias independently.
    frozen=overlapping_chunks(s);blocked=set()
    for i,c in enumerate(s['nametable']['streams']):
        if i in frozen:
            a=int(c['ppu_offset_hex'],16)-0x2000;blocked.update(range(a,a+len(bytes.fromhex(c['decoded_hex']))))
    cells={xy for xy in cells if tile_addr(*xy) not in blocked}
    if preserve_animated:cells-=set(map(tuple,RUNTIME['stages'][s['id']]))
    quads={xy for xy in quads if attr_addr(*xy) not in blocked and all((xy[0]+dx,xy[1]+dy) in cells for dx in (0,1) for dy in (0,1))}
    return cells,quads

def la_logo_cells(s):
    if s['id']!='los_angeles':return set()
    owned=set()
    for ch in s['nametable']['streams']:
        if ch['exclusive']:
            a=int(ch['ppu_offset_hex'],16)-0x2000
            owned.update(range(a,a+len(bytes.fromhex(ch['decoded_hex']))))
    return {(x,y) for x in (20,21,22,23,26,27,28,29) for y in range(8,14) if tile_addr(x,y) in owned}

def region_mask(s,expanded=False,preserve_animated=False,fidelity=False,placement='scene'):
    im=Image.new('L',(512,240))
    if placement=='backdrop':
        cells={(x,y) for x,y in get_profile(s,False,True)[0] if y<9}
    else:
        cells=get_profile(s,expanded,preserve_animated)[0]
        if fidelity:cells|=la_logo_cells(s)|{(x,y) for x in (19,30) for y in (12,13)}
    for x,y in cells:im.paste(255,(x*8,y*8,x*8+8,y*8+8))
    return im

def optimize_palette(target,nt,cells,quads,palette,editable,quality=False,chromatic=False,priority=None):
    # Histograms quantized to the nearest NES color accelerate coordinate search.
    # Unit = attribute quadrant when fully editable, otherwise one fixed tile.
    units=[];seen=set()
    for x,y in sorted(cells,key=lambda t:(t[1],t[0])):
        qxy=(x//2*2,y//2*2)
        if qxy in quads:
            if qxy in seen:continue
            seen.add(qxy);xx,yy=qxy
            unit=target[yy*8:yy*8+16,xx*8:xx*8+16]
            allowed=-1
        else:unit=target[y*8:y*8+8,x*8:x*8+8];allowed=pal_index(nt,x,y)
        h,w=unit.shape[:2]
        if allowed>=0:xx,yy=x,y
        weight=None if priority is None else priority[yy*8:yy*8+h,xx*8:xx*8+w].ravel()
        units.append((unit.reshape(-1,3),allowed,weight))
    dist=((RGB[:,None]-RGB[None,:])**2).sum(2)
    if chromatic:
        c=RGB-RGB.mean(1,keepdims=True);dist+=2*((c[:,None]-c[None,:])**2).sum(2)
    hist=np.zeros((len(units),64),np.float32)
    fixed=np.array([q for _,q,_ in units])
    for i,(px,_,weight) in enumerate(units):
        nearest=((px[:,None,:]-RGB[None,:,:])**2).sum(2).argmin(1)
        hist[i]=np.bincount(nearest,weights=weight,minlength=64)
    p=list(palette)
    if quality:
        # Protect small saturated details (brick, vegetation, banners) from
        # being outweighed by hundreds of almost identical sky pixels.
        freq=hist.sum(0);peak=max(1,float(freq.max()))
        weights=np.minimum(6 if chromatic else 2.6,(peak/np.maximum(1,freq))**(.4 if chromatic else .2))
        hist*=weights
    # All 64 NES colors, excluding duplicate/unsafe blacker-than-black values.
    choices=sorted(set([i for i in range(64) if i%16 not in (13,14,15)]+[0x0f]+p))
    def objective(v):
        loss=hist@dist[np.asarray(v).reshape(4,4)].min(1).T
        return float(np.where(fixed<0,loss.min(1),loss[np.arange(len(units)),fixed.clip(0)]).sum())
    seeds=[list(p)]
    if quality:
        # Different palette partitions avoid a local minimum where green,
        # brick and sky have all been assigned to the same four colors.
        for seed in [(0x22,0x07,0x17,0x22,0x29),(0x22,0x19,0x29,0x22,0x17),(0x22,0x17,0x29,0x22,0x19),(0x22,0x07,0x27,0x22,0x19)]:
            v=list(p)
            for k,z in zip((1,2,3,10,11),seed):
                if k in editable:v[k]=z
            seeds.append(v)
    # Data-driven seed: pick frequent NES colors from the target so the
    # coordinate search starts near the image's real dominant tones.
    if quality and editable:
        freq=hist.sum(0).copy()
        for base_col in p:
            freq[base_col]*=0.25
        ranked=[int(i) for i in np.argsort(-freq) if i in choices]
        v=list(p);ri=0
        for slot in editable:
            while ri < len(ranked) and ranked[ri] in v:
                ri+=1
            if ri < len(ranked):v[slot]=ranked[ri];ri+=1
        seeds.append(v)
    winner=None;winner_error=float('inf')
    for v in seeds:
        p=v.copy()
        for _ in range(4 if quality else 2):
            changed=False
            for slot in editable:
                old=p[slot];best=objective(p);val=old
                for k in choices:
                    p[slot]=k;e=objective(p)
                    if e<best-1:best=e;val=k
                p[slot]=val;changed|=old!=val
            if not changed:break
        e=objective(p)
        if e<winner_error:winner=p.copy();winner_error=e
    return winner

def set_attrs(target,nt,cells,quads,p,priority=None):
    n=bytearray(nt);pc=RGB[np.asarray(p).reshape(4,4)]
    for x,y in sorted(quads):
        patch=target[y*8:y*8+16,x*8:x*8+16].reshape(-1,3)
        err=((patch[:,None,None,:]-pc[None,:,:,:])**2).sum(3).min(2)
        if priority is not None:err*=priority[y*8:y*8+16,x*8:x*8+16].reshape(-1,1)
        error=err.sum(0)
        old=pal_index(nt,x,y);q=min(range(4),key=lambda q:(error[q],q!=old))
        a=attr_addr(x,y);shift=attr_shift(x,y);n[a]=(n[a]&~(3<<shift))|(q<<shift)
    return n

def tile_cost(pixels,qs,patterns,p,weights=None):
    pc=RGB[np.asarray(p).reshape(4,4)][qs]
    # cost[i,pattern] = sum RGB squared errors; every palette index is legal.
    error=((pixels[:,:,None,:]-pc[:,None,:,:])**2).sum(3).astype(np.float32)
    # Preserve contours and character details rather than optimizing only flat
    # color areas. The reported RMSE remains unweighted and independently rendered.
    raster=pixels.reshape(-1,8,8,3)
    edge=np.zeros(raster.shape[:3],np.float32)
    horizontal=np.max(np.abs(raster[:,:,1:]-raster[:,:,:-1]),axis=3)
    vertical=np.max(np.abs(raster[:,1:]-raster[:,:-1]),axis=3)
    edge[:,:,1:]=np.maximum(edge[:,:,1:],horizontal);edge[:,:,:-1]=np.maximum(edge[:,:,:-1],horizontal)
    edge[:,1:]=np.maximum(edge[:,1:],vertical);edge[:,:-1]=np.maximum(edge[:,:-1],vertical)
    error*=1+.6*edge.reshape(-1,64,1)/255
    if weights is not None:error*=weights[:,:,None]
    one=(patterns[:,:,None]==np.arange(4)).reshape(len(patterns),256).astype(np.float32)
    return error.reshape(len(pixels),256)@one.T

def train_tiles(target,n,cells,oldnt,original_patterns,slots,p,priority=None):
    xy=sorted(cells,key=lambda t:(t[1],t[0]))
    px=np.asarray([target[y*8:y*8+8,x*8:x*8+8].reshape(64,3) for x,y in xy],np.float32)
    q=np.asarray([pal_index(n,x,y) for x,y in xy])
    weights=None if priority is None else np.asarray([priority[y*8:y*8+8,x*8:x*8+8].reshape(64) for x,y in xy])
    pc=RGB[np.asarray(p).reshape(4,4)][q]
    desired=((px[:,:,None,:]-pc[:,None,:,:])**2).sum(3).argmin(2).astype(np.uint8)
    outside={oldnt[tile_addr(x,y)] for y in range(30) for x in range(64) if (x,y) not in cells}
    free=sorted(set(slots)-outside)
    fixed=sorted(set(range(256))-set(free))
    pool=np.unique(np.concatenate([desired,original_patterns[free]],axis=0),axis=0)
    # Existing fixed slots may be referenced freely, without modifying them.
    base_cost=tile_cost(px,q,original_patterns[fixed],p,weights)
    cost=tile_cost(px,q,pool,p,weights)
    best=base_cost.min(1);selected=[]
    for slot in free:
        gain=np.maximum(best[:,None]-cost,0).sum(0)
        k=int(gain.argmax())
        if gain[k]<1:break
        selected.append(k);best=np.minimum(best,cost[:,k])
    # Deterministic assignment prefers preserving the physical tile if possible.
    result=original_patterns.copy();remaining=set(free);assigned=[]
    for k in selected:
        exact=[t for t in sorted(remaining) if np.array_equal(original_patterns[t],pool[k])]
        if exact:
            t=exact[0];remaining.remove(t);assigned.append((t,k))
        else:assigned.append((None,k))
    for t,k in assigned:
        if t is None:t=min(remaining);remaining.remove(t)
        result[t]=pool[k]
    return xy,tile_cost(px,q,result,p,weights),result

def crowd_strip(target,oldnt,patterns,p,samples=None,heads=None):
    """Coherent repeating 4x2 tile strip sampled from the supplied panorama.

    Original LA crowd is a repeating C4..C7 / D4..D7 sequence. The animation
    writes C8..CB / D8..DB; give both frames the same imported art so it
    never switches back to the original crowd or exposes mixed fragments.
    """
    roles=list(range(0xc4,0xc8))+list(range(0xd4,0xd8))
    positions={t:[] for t in roles}
    for y in range(9,18):
        for x in range(49):
            t=oldnt[tile_addr(x,y)]
            if t in positions:positions[t].append(target[y*8:y*8+8,x*8:x*8+8])
    palette=RGB[np.asarray(p[4:8])]
    best=None;bestval=float('inf');bestpos=None
    if heads is not None:
        if not isinstance(heads,list) or len(heads)!=4:raise ValueError('Quatre rectangles de têtes du public requis')
        out=patterns.copy()
        for t,box in enumerate(heads,0xc4):
            if not isinstance(box,list) or len(box)!=4 or any(type(x) is not int for x in box):raise ValueError('Rectangle public invalide')
            x,y,w,h=box
            if not (0<=x and 0<=y and 2<=w<=64 and 2<=h<=64 and x+w<=392 and y+h<=240):raise ValueError('Rectangle public hors image')
            im=Image.fromarray(target[y:y+h,x:x+w].astype(np.uint8)).resize((8,8),Image.Resampling.NEAREST)
            a=np.asarray(im,dtype=np.float32)
            tile=((a[:,:,None,:]-palette[None,None,:,:])**2).sum(3).argmin(2).astype(np.uint8).reshape(64)
            out[t]=tile;out[t+4]=tile
        # Original body tiles have the correct structure beneath the 8x8
        # heads; keep their animation patterns visibly intact.
        return out,heads
    if samples is not None:
        if not isinstance(samples,list) or len(samples)!=2:raise ValueError('Deux rectangles de public requis')
        panels=[]
        for box in samples:
            if not isinstance(box,list) or len(box)!=4 or any(type(x) is not int for x in box):raise ValueError('Rectangle public invalide')
            x,y,w,h=box
            if not (0<=x and 0<=y and 2<=w<=64 and 2<=h<=64 and x+w<=392 and y+h<=240):raise ValueError('Rectangle public hors image')
            # Import a genuine contiguous crop, scaled into an intact
            # 16x16 metatile; never redraw or synthesize characters.
            crop=Image.fromarray(target[y:y+h,x:x+w].astype(np.uint8)).resize((16,16),Image.Resampling.NEAREST)
            a=np.asarray(crop,dtype=np.float32)
            panels.append(((a[:,:,None,:]-palette[None,None,:,:])**2).sum(3).argmin(2).astype(np.uint8))
        mat=np.concatenate(panels,axis=1)
        best=[mat[yy*8:yy*8+8,xx*8:xx*8+8].reshape(64) for yy in range(2) for xx in range(4)]
        out=patterns.copy()
        for t,arr in zip(roles,best):out[t]=arr;out[t+4]=arr
        return out,samples
    # Whole strips, not independently chosen tiles: faces align at seams.
    for y in (72,74,76,78,80):
        for x in list(range(0,128,2))+list(range(248,361,2)):
            patch=target[y:y+16,x:x+32]
            if patch.shape!=(16,32,3):continue
            dst=((patch[:,:,None,:]-palette[None,None,:,:])**2).sum(3).argmin(2).astype(np.uint8)
            tiles=[dst[yy*8:yy*8+8,xx*8:xx*8+8].reshape(64) for yy in range(2) for xx in range(4)]
            error=0.
            for t,arr in zip(roles,tiles):
                col=palette[arr].reshape(8,8,3)
                for v in positions[t]:error+=float(((col-v)**2).sum())
            # Favor strips with recognizable contrast, rather than flat gray.
            error+=float(((patch-palette[dst])**2).sum())*2
            if error<bestval:bestval=error;best=tiles;bestpos=(x,y)
    assert best is not None
    out=patterns.copy()
    for t,arr in zip(roles,best):out[t]=arr;out[t+4]=arr
    return out,bestpos

def crowd_search(target,oldnt,patterns,p,cells,quads,n):
    """Search coherent strips directly in the imported audience band.
    Rank each source crop against the repeated runtime IDs and their real
    16x16 attribute constraints, not its appearance in isolation.
    """
    roles=list(range(0xc4,0xc8))+list(range(0xd4,0xd8))
    palette=RGB[np.asarray(p).reshape(4,4)]
    # Generate intact strips at several source scales; no synthetic artwork.
    strips=[];boxes=[];source_loss=[]
    for w,h in ((32,16),(40,16),(48,20),(56,22),(32,12),(40,20)):
        for y in range(72,97-h,2):
            for x in list(range(0,153-w,4))+list(range(240,393-w,4)):
                crop=Image.fromarray(target[y:y+h,x:x+w].astype(np.uint8))
                for filt in (Image.Resampling.NEAREST,Image.Resampling.LANCZOS):
                    px=np.asarray(crop.resize((32,16),filt),dtype=np.float32)
                    ix=((px[:,:,None,:]-palette[1][None,None,:,:])**2).sum(3).argmin(2).astype(np.uint8)
                    # Reject overly flat samples and penalize lost source detail.
                    if len(np.unique(ix))<3:continue
                    # Maintain strong dark / light separation for readable motifs.
                    error=np.mean((px-palette[1][ix])**2)
                    contrast=np.std(palette[1][ix].mean(2))
                    strips.append(ix.reshape(2,8,4,8).transpose(0,2,1,3).reshape(8,64))
                    boxes.append([x,y,w,h,int(filt)])
                    source_loss.append(error+max(0,55-contrast)**2*2)
    if not strips:return crowd_strip(target,oldnt,patterns,p)
    # Include the previously approved strategy as a real candidate.
    old,box=crowd_strip(target,oldnt,patterns,p)
    strips.append(old[roles]);boxes.append(list(box));source_loss.append(0)
    strips=np.asarray(strips,np.uint8)
    flat=(strips[:,:,:,None]==np.arange(4)).reshape(len(strips),-1).astype(np.float32)
    # Per-quadrant objective. Fixed tiles and editable pixels have independent
    # costs, while the crowd pixels depend on each proposed source strip.
    score=np.zeros(len(strips),np.float32);count=0
    cq=set(quads)
    groups={(x//2*2,y//2*2) for y in range(9,18) for x in range(49)
            if oldnt[tile_addr(x,y)] in roles and (x,y) not in cells}
    # Evaluate original restricted quads as well as editable ones.
    for x,y in sorted(groups):
        errors=np.zeros((4,8,64,4),np.float32);fixed=np.zeros(4,np.float32);num=0
        for yy in (y,y+1):
            for xx in (x,x+1):
                if xx>=49:continue
                t=oldnt[tile_addr(xx,yy)]
                patch=target[yy*8:yy*8+8,xx*8:xx*8+8].reshape(64,3)
                e=((patch[None,:,None,:]-palette[:,None,:,:])**2).sum(3)
                if (xx,yy) not in cells and t in roles:
                    errors[:,roles.index(t)]+=e;num+=1
                elif (xx,yy) in cells:fixed+=e.min(2).sum(1)
                else:fixed+=e[:,np.arange(64),patterns[t]].sum(1)
        if not num:continue
        count+=num
        if (x,y) in cq:qs=list(range(4))
        else:qs=[pal_index(n,x,y)]
        costs=flat@errors[qs].reshape(len(qs),-1).T+fixed[qs]
        score+=costs.min(1)
    # The small source-loss term breaks ties in favor of crisp, intact crops.
    score/=max(1,count*64*3)
    score+=np.asarray(source_loss,np.float32)*.08
    k=int(score.argmin());out=patterns.copy()
    for t,a in zip(roles,strips[k]):out[t]=a;out[t+4]=a
    return out,boxes[k]


def refine_crowd(target,nt,n,patterns,p,cells,strength):
    """Palette-aware refinement of the repeated source strip. The source
    pattern is a regularizer: do not trade recognizable outlines for averages.
    """
    if not strength:return patterns
    if type(strength) is not int or strength not in (1,2,3):raise ValueError('Raffinement public invalide')
    pc=RGB[np.asarray(p).reshape(4,4)];out=patterns.copy()
    for t in list(range(0xc4,0xc8))+list(range(0xd4,0xd8)):
        pts=[(x,y) for y in range(9,18) for x in range(49) if (x,y) not in cells and nt[tile_addr(x,y)]==t]
        if not pts:continue
        a=np.asarray([target[y*8:y*8+8,x*8:x*8+8].reshape(64,3) for x,y in pts])
        q=[pal_index(n,x,y) for x,y in pts]
        e=((a[:,:,None,:]-pc[q,None,:,:])**2).sum(3).mean(0)
        # Penalty relative to the actual source strip, preserving its contrast
        # and dark outlines. Strength 3 is less conservative than strength 1.
        prior=patterns[t]
        e+=((np.arange(4)[None,:]!=prior[:,None])*(22000/strength))
        e+=((prior[:,None]==0)&(np.arange(4)[None,:]!=0))*(7500/strength)
        ix=e.argmin(1).astype(np.uint8)
        out[t]=ix;out[t+4]=ix
    return out


def refine_assigned_tiles(target,n,cells,oldnt,slots,patterns,p,mode,priority=None):
    """Refit exclusive CHR patterns to the *actual* post-RLE assignments.
    The compressed layout stays byte-for-byte unchanged. Never touch tiles
    referenced outside the authorised region or runtime-reserved slots.
    """
    if mode=='none':return patterns
    if mode not in ('medoid','pixel'):raise ValueError('Raffinement des tuiles invalide')
    outside={oldnt[tile_addr(x,y)] for y in range(30) for x in range(64) if (x,y) not in cells}
    free=set(slots)-outside
    uses={}
    for x,y in sorted(cells):
        t=n[tile_addr(x,y)]
        if t in free:uses.setdefault(t,[]).append((x,y))
    out=patterns.copy();pc=RGB[np.asarray(p).reshape(4,4)]
    for t,points in uses.items():
        px=np.asarray([target[y*8:y*8+8,x*8:x*8+8].reshape(64,3) for x,y in points])
        q=np.asarray([pal_index(n,x,y) for x,y in points])
        e=((px[:,:,None,:]-pc[q,None,:,:])**2).sum(3)
        weights=None if priority is None else np.asarray([priority[y*8:y*8+8,x*8:x*8+8].reshape(64) for x,y in points])
        if weights is not None:e*=weights[:,:,None]
        if mode=='pixel':out[t]=e.sum(0).argmin(1)
        else:
            pool=np.unique(np.concatenate([e.argmin(2),patterns[t:t+1]],axis=0),axis=0).astype(np.uint8)
            losses=tile_cost(px,q,pool,p,weights).sum(0)
            out[t]=pool[int(losses.argmin())]
    return out


def exact_fit(chunk,cost,quality=False):
    """Choose tile IDs and legal RLE packets jointly within the original budget.
    Every fixed byte has infinite cost except its required value. Original
    packets are always candidates; extended uniform runs are also supported.
    """
    old=bytes.fromhex(chunk['decoded_hex']);budget=len(bytes.fromhex(chunk['encoded_hex']));N=len(old)
    # Fast path, including all four proven codecs.
    ideal=bytes(cost.argmin(1).astype(np.uint8))
    try:return ideal,encode_chunk(chunk,ideal),False
    except (ValueError,RecursionError):pass
    oldpack={};at=0
    for pkt in chunk['packet_shapes']:
        l=pkt['decoded_len'];oldpack[at]=(l,bytes.fromhex(pkt['raw_hex']));at+=l
    best=cost.min(1);choice=cost.argmin(1)
    dp=np.full((N+1,budget+1),INF,np.float64);dp[N,0]=0
    # kind 1 literal, 2 repeat, 3 extended repeat, 4 original packet
    decisions=np.zeros((N,budget+1,3),np.int16)
    fact={}
    for n in range(64,N+1):
        for k in range(1,64):
            if n%k==0 and 2<=n//k<=255:fact[n]=(k,n//k);break
    for i in range(N-1,-1,-1):
        def update(n,b,e,k,v=0):
            if b>budget or e>=INF:return
            cand=dp[i+n,:budget+1-b]+e;current=dp[i,b:]
            m=cand<current
            current[m]=cand[m]
            decisions[i,b:][m]=(n,k,v)
        limit=min(63,N-i)
        agg=np.zeros(256,np.float64);lit=0.
        # Uniform runs longer than 63 supported by verified 0x80 family.
        for n in range(1,N-i+1):
            agg+=cost[i+n-1];v=int(agg.argmin());err=agg[v]
            if n<=limit:
                lit+=best[i+n-1];update(n,n+1,lit,1)
                update(n,2,err,2,v)
            elif n in fact:update(n,3,err,3,v)
            # Cannot have a longer compatible uniform run once all choices forbidden.
            if n>=limit and err>=INF:break
        if quality:
            for period in range(2,min(9,(N-i)//2+1)):
                agg2=np.zeros((period,256),np.float64)
                for repeats in range(1,min(12,(N-i)//period)+1):
                    agg2+=cost[i+(repeats-1)*period:i+repeats*period]
                    if repeats<2:continue
                    error=float(agg2.min(1).sum())
                    if error>=INF:break
                    update(period*repeats,period+2,error,5,period)
        if i in oldpack:
            n,raw=oldpack[i]
            e=float(cost[np.arange(i,i+n),np.frombuffer(old[i:i+n],dtype=np.uint8)].sum())
            update(n,len(raw),e,4)
    if dp[0,budget]>=INF:raise RLEBudgetError('Aucun encodage RLE compatible avec les zones protégées')
    i=0;left=budget;plain=bytearray();raw=bytearray()
    while i<N:
        n,k,v=map(int,decisions[i,left]);assert n and k
        if k==1:
            b=bytes(choice[i:i+n].astype(np.uint8));packet=bytes([0x40+n])+b
        elif k==2:b=bytes([v])*n;packet=bytes([n,v])
        elif k==3:
            a,r=fact[n];b=bytes([v])*n;packet=bytes([0x80+a,r,v])
        elif k==5:
            period=v;r=n//period
            vbytes=bytes(cost[i:i+n].reshape(r,period,256).sum(0).argmin(1).astype(np.uint8))
            b=vbytes*r;packet=bytes([0xc0+period,r])+vbytes
        else:b=old[i:i+n];packet=oldpack[i][1]
        plain.extend(b);raw.extend(packet);left-=len(packet);i+=n
    assert left==0 and len(plain)==N
    return bytes(plain),bytes(raw),True

def panorama(original,base,s,im,options):
    if not isinstance(options,dict):raise ValueError('Options panorama invalides')
    expanded=options.get('expanded',False);auto=options.get('auto_palette',True);preserve=options.get('preserve_animated',False);fidelity=options.get('high_fidelity',False)
    if type(expanded) is not bool or type(auto) is not bool or type(preserve) is not bool or type(fidelity) is not bool:raise ValueError('Options panorama invalides')
    placement = options.get('placement','scene')
    backdrop = placement == 'backdrop'
    if backdrop:
        # A standalone landscape owns the static cells above the audience.
        expanded, preserve, fidelity = False, True, False
    mmc3_split=options.get('mmc3_split',False)
    if type(mmc3_split) is not bool:raise ValueError('Option moteur MMC3 invalide')
    if mmc3_split:
        from mmc3_stage_engine import apply_mmc3_split_panorama, is_mmc3_stage_supported
        if not is_mmc3_stage_supported(s['id']) or backdrop:
            raise ValueError('Moteur MMC3 split : terrain compatible en vue complète requis')
        if not fidelity or not expanded or preserve:
            raise ValueError('Moteur MMC3 split : mode Haute fidélité requis')
        presets={'architecture':[0x22,0x07,0x17,0x22,0x19],
                 'garden':[0x22,0x19,0x17,0x22,0x29],
                 'warm':[0x22,0x19,0x27,0x22,0x29],
                 'bright':[0x22,0x29,0x17,0x22,0x19],
                 'earth':[0x22,0x08,0x17,0x22,0x29],
                 'forest':[0x22,0x19,0x18,0x22,0x29],
                 'copper':[0x22,0x07,0x17,0x22,0x29],
                 'leaf':[0x22,0x1a,0x17,0x22,0x2a],
                 'moss':[0x22,0x29,0x17,0x22,0x1a],
                 'scenery':[0x22,0x19,0x29,0x22,0x17],
                 'scenery_dark':[0x22,0x09,0x29,0x22,0x17],
                 'scenery_brown':[0x22,0x19,0x29,0x22,0x07],
                 'scenery_lime':[0x22,0x19,0x2a,0x22,0x17],
                 'scenery_jade':[0x22,0x0a,0x29,0x22,0x17]}
        return apply_mmc3_split_panorama(original,base,s,im,options,LA_AUDIT,get_profile,la_logo_cells,optimize_palette,presets)
    if fidelity and (s['id']!='los_angeles' or not expanded or preserve):raise ValueError('Haute fidélité : Los Angeles, boîtier étendu et public personnalisé requis')
    if options.get('tile_refine','none') not in ('none','medoid','pixel'):raise ValueError('Raffinement des tuiles invalide')
    if options.get('crowd_strategy','strip') not in ('strip','coherent'):raise ValueError('Stratégie public invalide')
    if type(options.get('lock_attributes',False)) is not bool:raise ValueError('Option attributs invalide')
    if fidelity and any(type(options.get(k,True)) is not bool for k in ('casing_art','crowd_color','crowd_detail')):raise ValueError('Options haute fidélité invalides')
    h=validate_source(original)
    from common import sha256
    if RUNTIME['source_sha256']!=sha256(original):raise ValueError('Audit runtime incompatible')
    oldnt=bytes.fromhex(s['nametable']['decoded_hex'])
    p0=[int(c,16) for c in s['palettes']['original_16_bytes_hex']]
    p=p0.copy();cells,quads=get_profile(s,expanded,preserve)
    if backdrop:
        cells = {(x,y) for x,y in cells if y<9}
        quads = {(x,y) for x,y in quads if y+1<9}
    runtime=set(map(tuple,RUNTIME["stages"][s["id"]]))
    dynamic_cells=get_profile(s,expanded)[0]&runtime
    dynamic_count=len(dynamic_cells)
    locked_groups={pal_index(oldnt,*xy) for xy in dynamic_cells} if preserve else set()
    casing_allowed=expanded and s["id"] in CASING and CASING[s["id"]]//4 not in locked_groups
    ref=Image.open(ROOT/s['reference_png']).convert('RGB')
    target_im=fit_target(im,ref,options.get('trim',True),options.get('crop'),options.get('resampling','pixel'),placement)
    target=np.asarray(target_im,dtype=np.float32)
    # Quality allocation is driven by the imported image, not hand-drawn
    # objects. Preserve the neutral target for reporting and comparison.
    sp=options.get('scenery_priority',0);ss=options.get('scenery_sharp',0)
    if type(sp) is not int or sp not in (0,1,2,3) or type(ss) is not int or ss not in (0,1,2):raise ValueError('Réglage paysage invalide')
    if backdrop:sp=ss=0
    priority=None;target_original=target
    if sp or ss:
        if not fidelity:raise ValueError('Priorité paysage : haute fidélité requise')
        # Estimate dominant scenery color from the top band; little details
        # and silhouettes receive more tile/RLE budget than flat sky.
        band=target[:72];colors=(band.astype(np.int32)//24).reshape(-1,3)
        vals,counts=np.unique(colors,axis=0,return_counts=True)
        dominant=vals[counts.argmax()]
        pixels=band[(colors==dominant).all(1).reshape(band.shape[:2])]
        bg=np.median(pixels,axis=0)
        distance=np.linalg.norm(band-bg,axis=2)
        fg=np.clip((distance-28)/95,0,1)
        smooth=np.asarray(target_im.filter(ImageFilter.GaussianBlur(.75)),np.float32)
        detail=np.max(np.abs(target-smooth),axis=2)
        priority=np.ones(target.shape[:2],np.float32)
        # Keep the crowd and board budget, prioritizing unusual colors and
        # fine contours in the scenery area. No change to source image.
        priority[:72]+=sp*(.4+1.4*fg+.8*np.minimum(detail[:72]/70,1))
        if ss:
            target=target.copy()
            # Dark/light local detail enhancement only inside foreground,
            # not flat sky and not live score. Derived from the image itself.
            enhanced=np.clip(band+(band-smooth[:72])*(ss*.65)*fg[:,:,None],0,255)
            target[:72]=enhanced
    full_cells=set(cells);crowd_ids=set();extra_allowed=set();logo_cells=set();crowd_quads=set()
    if fidelity:
        if LA_AUDIT['source_sha256']!=sha256(original):raise ValueError('Audit banques LA incompatible')
        crowd_ids=set(LA_AUDIT['crowd_ids'])
        # The two sponsor end columns are static and were previously
        # excluded with the oversized central casing rectangle.
        owned=set()
        for ch in s['nametable']['streams']:
            if ch['exclusive']:
                a=int(ch['ppu_offset_hex'],16)-0x2000;owned.update(range(a,a+len(bytes.fromhex(ch['decoded_hex']))))
        banner_ends={(x,y) for x in (19,30) for y in (12,13) if tile_addr(x,y) in owned}
        cells|=banner_ends;full_cells|=banner_ends
        for x in (18,30):
            if attr_addr(x,12) in owned and all((x+dx,12+dy) in cells for dx in (0,1) for dy in (0,1)):quads.add((x,12))
        if options.get('casing_art',True):
            # Interior of the two lower cabinet panels, never the digits,
            # borders, net or court. Restored by the existing point overlay
            # code from stage data; tested against synchronized captures.
            logo_cells=la_logo_cells(s)
            cells|=logo_cells;full_cells|=logo_cells

        # Keep original nametable IDs for crowd: the animated routine will
        # rewrite those same IDs. Their pixels are changed in private CHR.
        crowd_locked=set(map(tuple,LA_AUDIT['crowd_positions']))
        # Only the cells actually rewritten by the game must keep their
        # tile IDs. Other crowd cells may use private custom patterns.
        if not options.get('crowd_detail',True):
            crowd_locked|={xy for xy in cells if oldnt[tile_addr(*xy)] in crowd_ids}
        crowd_quads={xy for xy in quads if any((xy[0]+dx,xy[1]+dy) in crowd_locked for dx in (0,1) for dy in (0,1))}
        cells-=crowd_locked
        quads={xy for xy in quads if all((xy[0]+dx,xy[1]+dy) in cells for dx in (0,1) for dy in (0,1))}
        # Panorama ends at x=391 (camera range 0..136). Attribute quadrant
        # x=48 also includes invisible tile column 49; change only its
        # color selector where both visible tiles are editable.
        for y in range(0,14,2):
            if all((48,yy) in cells for yy in (y,y+1)):
                a=attr_addr(48,y)
                if any(ch['exclusive'] and int(ch['ppu_offset_hex'],16)-0x2000<=a<int(ch['ppu_offset_hex'],16)-0x2000+len(bytes.fromhex(ch['decoded_hex'])) for ch in s['nametable']['streams']):quads.add((48,y))

        # Slots 1 and 3 only used in the editable scenery and new static
        # side strips. Slot 15 changes the casing's cyan frame to match
        # the target, preserving white digits and black interiors.
        extra_allowed={1,3,15}
        frame=target[27:62,166:178].reshape(-1,3)
        warm=frame[(frame[:,0]>150)&(frame[:,1]>70)&(frame[:,0]>frame[:,1]+20)&(frame[:,1]>frame[:,2]+20)]
        if len(warm):
            v=np.median(warm,axis=0)
            candidates=[0x17,0x26,0x27,0x28,0x37]
            p[15]=min(candidates,key=lambda k:float(((RGB[k]-v)**2).sum()))

    # Only the proven LA decorative casing palette slot; explicit request.
    if casing_allowed:
        # Sample two casing areas below the score, outside the central net.
        v=np.median(np.concatenate([target[75:100,166:186].reshape(-1,3),target[75:100,211:231].reshape(-1,3)]),axis=0)
        # Avoid near-white/black casing that would make the live panel unreadable.
        candidates=[i for i in range(64) if i%16 not in (0,13,14,15) and 35<RGB[i].mean()<205]
        p[CASING[s['id']]]=min(candidates,key=lambda i:float(((RGB[i]-v)**2).sum()))
    palette_mode=options.get('fidelity_palette','auto')
    presets={'architecture':[0x22,0x07,0x17,0x22,0x19],
             'garden':[0x22,0x19,0x17,0x22,0x29],
             'warm':[0x22,0x19,0x27,0x22,0x29],
             'bright':[0x22,0x29,0x17,0x22,0x19],
             'earth':[0x22,0x08,0x17,0x22,0x29],
             'forest':[0x22,0x19,0x18,0x22,0x29],
             'copper':[0x22,0x07,0x17,0x22,0x29],
             'leaf':[0x22,0x1a,0x17,0x22,0x2a],
             'moss':[0x22,0x29,0x17,0x22,0x1a],
             # Both greens share one 16x16 palette. The other palette
             # has sky, white and brick; enables real pipe side shading.
             'scenery':[0x22,0x19,0x29,0x22,0x17],
             'scenery_dark':[0x22,0x09,0x29,0x22,0x17],
             'scenery_brown':[0x22,0x19,0x29,0x22,0x07],
             'scenery_lime':[0x22,0x19,0x2a,0x22,0x17],
             'scenery_jade':[0x22,0x0a,0x29,0x22,0x17]}
    def _editable_colors():
        ec=[k for k in sorted(set(s['palettes']['editable_indices']) | (extra_allowed-{15})) if k//4 not in locked_groups]
        if backdrop:
            banks=s['chr_banks']['background_1k_banks']; chr_start=h['chr_file_offset']
            indices=[set(decode_tile(original[o:o+16])) for t in range(256) for o in (chr_start+banks[t//64]*1024+t%64*16,)]
            used_outside={4*pal_index(oldnt,x,y)+i for y in range(30) for x in range(64) if (x,y) not in cells for i in indices[oldnt[tile_addr(x,y)]]}
            ec=[k for k in ec if k not in used_outside]
        return ec
    if auto and not s['palettes']['dynamic'] and (not fidelity or palette_mode in ('auto','chromatic')):
        p=optimize_palette(target,oldnt,cells,quads,p,_editable_colors(),fidelity,palette_mode=='chromatic',priority)
    if fidelity and palette_mode not in ('auto','chromatic'):
        if palette_mode not in presets:raise ValueError('Palette haute fidélité inconnue')
        for k,v in zip((1,2,3,10,11),presets[palette_mode]):p[k]=v
    n=set_attrs(target,oldnt,cells,quads,p,priority)
    # Joint pass (safe): re-optimize palette against chosen attributes, then re-assign attrs.
    if auto and not s['palettes']['dynamic'] and (not fidelity or palette_mode in ('auto','chromatic')):
        p=optimize_palette(target,n,cells,quads,p,_editable_colors(),fidelity,palette_mode=='chromatic',priority)
        n=set_attrs(target,oldnt,cells,quads,p,priority)
    if options.get('lock_attributes',False):n=bytearray(oldnt)
    if fidelity:
        # Banner icons must remain in warm/white palettes, not the green
        # lawn palette. Avoid green coin/mushroom fragments at panel ends.
        pc=RGB[np.asarray(p).reshape(4,4)]
        for x,y in quads:
            if y!=12:continue
            patch=target[y*8:y*8+16,x*8:x*8+16].reshape(-1,3)
            q=min((1,3),key=lambda k:float(((patch[:,None,:]-pc[k][None,:,:])**2).sum(2).min(1).sum()))
            a=attr_addr(x,y);shift=attr_shift(x,y);n[a]=(n[a]&~(3<<shift))|(q<<shift)
        # Border quads x=4/44 contain original black/white-only tiles
        # (AA/BA, 85/A9/B9). Palette 1 shares the exact black/white
        # entries with palette 2, so only the editable banner art changes.
        for x in (4,44):
            a=attr_addr(x,12);shift=attr_shift(x,12);n[a]=(n[a]&~(3<<shift))|(1<<shift)
    chunks=s['nametable']['streams'];frozen=overlapping_chunks(s)
    banks=s['chr_banks']['background_1k_banks'];chr0=h['chr_file_offset']
    physical=[chr0+banks[t//64]*1024+t%64*16 for t in range(256)]
    oldpat=np.asarray([decode_tile(original[o:o+16]) for o in physical],np.uint8)
    slots={t['tile_id'] for t in s['safe_chr_tiles']};crowdpos=None
    if fidelity:
        slots=(slots|set(range(128,256)))-set(LA_AUDIT['protected_runtime_ids'])-crowd_ids
        if options.get('crowd_strategy')=='coherent' and not options.get('crowd_samples') and not options.get('crowd_heads'):
            oldpat,crowdpos=crowd_search(target,oldnt,oldpat,p,cells,crowd_quads if options.get('crowd_color',True) else set(),n)
        else:oldpat,crowdpos=crowd_strip(target,oldnt,oldpat,p,options.get("crowd_samples"),options.get("crowd_heads"))
    if fidelity and options.get('crowd_color',True):
        # Attribute quadrants that cross the lawn and the audience receive
        # the palette giving the best joint match to fixed crowd motifs and
        # pixels that can still be remapped. No HUD or court quad is included.
        pc=RGB[np.asarray(p).reshape(4,4)]
        for x,y in sorted(crowd_quads):
            errors=np.zeros(4,dtype=float)
            for xx,yy in [(x+dx,y+dy) for dx in (0,1) for dy in (0,1)]:
                patch=target[yy*8:yy*8+8,xx*8:xx*8+8].reshape(64,3)
                t=oldnt[tile_addr(xx,yy)]
                if (xx,yy) not in cells:
                    pat=oldpat[t]
                    errors+=((pc[:,pat,:]-patch[None,:,:])**2).sum((1,2))
                else:
                    e=((patch[None,:,None,:]-pc[:,None,:,:])**2).sum(3).min(2)
                    if priority is not None:e*=priority[yy*8:yy*8+8,xx*8:xx*8+8].reshape(1,64)
                    errors+=e.sum(1)
            q=int(errors.argmin());a=attr_addr(x,y);shift=attr_shift(x,y)
            n[a]=(n[a]&~(3<<shift))|(q<<shift)
    if options.get('lock_attributes',False):n=bytearray(oldnt)
    if fidelity:oldpat=refine_crowd(target,oldnt,n,oldpat,p,cells,options.get('crowd_refine',0))
    # Attribute-only chunks must fit without changing protected attributes.
    attribute_fallbacks = 0
    for index,ch in enumerate(chunks):
        a=int(ch['ppu_offset_hex'],16)-0x2000;length=len(bytes.fromhex(ch['decoded_hex']))
        if not ch['exclusive'] or index in frozen:continue
        if all((k%1024)>=960 for k in range(a,a+length)):
            try:encode_chunk(ch,bytes(n[a:a+length]))
            except (ValueError,RecursionError):
                n[a:a+length]=oldnt[a:a+length]
                attribute_fallbacks += 1
    xy,cost,newpat=train_tiles(target,n,cells,oldnt,oldpat,slots,p,priority)
    lookup={tile_addr(x,y):i for i,(x,y) in enumerate(xy)}
    out=bytearray(base);rules=[];optimized=0
    def write(off,old,new,category):
        if len(old)!=len(new) or original[off:off+len(old)]!=old or out[off:off+len(old)]!=old:raise ValueError('Conflit avec une autre modification : '+s['id'])
        if old==new:return
        out[off:off+len(old)]=new;rules.append({'start':off,'end':off+len(old),'category':category,'source_rule':s['id']+':panorama'})
    # Fit the actual RLE layout; optionally iterate pattern and placement
    # together. Write the winning layout once, after all data checks.
    attrs=bytearray(n)
    def fit_layout(local_cost):
        nt=bytearray(attrs);segments=[];opt_count=0
        for index,ch in enumerate(chunks):
            a=int(ch['ppu_offset_hex'],16)-0x2000;old=bytes.fromhex(ch['decoded_hex']);length=len(old)
            if not ch['exclusive'] or index in frozen:
                if nt[a:a+length]!=oldnt[a:a+length]:raise ValueError('Attribut partagé')
                continue
            local=np.full((length,256),INF,np.float64)
            for i,k in enumerate(range(a,a+length)):
                if k in lookup:local[i]=local_cost[lookup[k]]
                else:local[i,nt[k]]=0
            plain,raw,used=exact_fit(ch,local,fidelity)
            if any(plain[i]!=nt[a+i] for i in range(length) if a+i not in lookup):raise AssertionError('Cellule protégée modifiée')
            nt[a:a+length]=plain;opt_count+=int(used)
            segments.append((16+int(ch['prg_offset_hex'],16),bytes.fromhex(ch['encoded_hex']),raw))
        return nt,segments,opt_count
    try:
        n,segments,optimized=fit_layout(cost)
    except RLEBudgetError:
        # With original attribute bytes and mutable tile choices, each original
        # packet is legal. Rebuild the dictionary against that palette layout.
        if attrs == oldnt:raise
        attrs = bytearray(oldnt)
        xy,cost,newpat=train_tiles(target,attrs,cells,oldnt,oldpat,slots,p,priority)
        n,segments,optimized=fit_layout(cost)
        attribute_fallbacks += 1
    refine_mode=options.get('tile_refine','none');passes=options.get('layout_refine',0)
    if type(passes) is not int or passes not in (0,1,2):raise ValueError('Nombre de passes invalide')
    for _ in range(passes):
        newpat=refine_assigned_tiles(target,n,cells,oldnt,slots,newpat,p,refine_mode,priority)
        px=np.asarray([target[y*8:y*8+8,x*8:x*8+8].reshape(64,3) for x,y in xy],np.float32)
        q=np.asarray([pal_index(n,x,y) for x,y in xy])
        n,segments,optimized=fit_layout(tile_cost(px,q,newpat,p,None if priority is None else np.asarray([priority[y*8:y*8+8,x*8:x*8+8].reshape(64) for x,y in xy])))
    for off,old,raw in segments:write(off,old,raw,'stage_nametable')
    # Verify all tile addresses against the independent original decoder.
    decoded=bytearray(2048);root=True
    for ch in chunks:
        if root:
            dst=int(ch['ppu_offset_hex'],16)
            plain,_=decode_stream(out[16:131088],int(ch['cpu_pointer_hex'],16),[2,3,14,15],dst)
            decoded[dst-0x2000:dst-0x2000+len(plain)]=plain
        root=bytes.fromhex(ch['chain_hex'])[2]==0
    if decoded!=n:raise AssertionError('Panorama : divergence de décompression')
    if fidelity and logo_cells:
        # A separate per-venue data table restores the board after POINT.
        # It is not the static nametable stream; synchronize only those
        # cabinet cells edited by the user. Court and net bytes stay exact.
        a=LA_AUDIT['restore_prg_offset']
        old=bytes.fromhex(LA_AUDIT['restore_original_hex']);new=bytearray(old)
        for i in range(len(new)):
            x=LA_AUDIT['restore_x']+i%LA_AUDIT['restore_width']
            y=LA_AUDIT['restore_y']+i//LA_AUDIT['restore_width']
            if (x,y) in logo_cells:new[i]=n[tile_addr(x,y)]
        write(16+a,old,bytes(new),'stage_restore')
    if fidelity:
        # The separate per-stage attribute restore record runs after the
        # POINT overlay. Synchronize with the final static attributes.
        a=LA_AUDIT['attr_restore_prg_offset']
        old=bytes.fromhex(LA_AUDIT['attr_restore_original_hex'])
        new=bytes(n[x-0x2000] for x in LA_AUDIT['attr_restore_ppu_addresses'])
        write(16+a,old,new,'stage_restore_attr')
    newpat=refine_assigned_tiles(target,n,cells,oldnt,slots,newpat,p,options.get('tile_refine','none'),priority)
    # Write only selected exclusive slots that are actually referenced.
    used_ids={n[tile_addr(x,y)] for x,y in cells}
    changes=0
    final_banks=list(banks)
    if fidelity:
        final_banks[2:4]=LA_AUDIT['new_banks']
        off=16+LA_AUDIT['table_prg_offset']
        write(off,bytes(LA_AUDIT['old_banks']),bytes(LA_AUDIT['new_banks']),'stage_bank_map')
        for j in (2,3):
            data=bytearray(original[chr0+banks[j]*1024:chr0+(banks[j]+1)*1024])
            for t in range(j*64,(j+1)*64):
                if t in crowd_ids or t in slots&used_ids:
                    tile=encode_tile(newpat[t].tolist());i=t%64*16
                    if tile!=data[i:i+16]:data[i:i+16]=tile;changes+=1
            off=chr0+final_banks[j]*1024
            write(off,bytes(1024),bytes(data),'stage_chr_private')
    for t in sorted(slots & used_ids):
        if fidelity and t>=128:continue
        b=encode_tile(newpat[t].tolist());o=physical[t]
        if b!=original[o:o+16]:write(o,original[o:o+16],b,'stage_chr');changes+=1
    allow=set(s['palettes']['editable_indices'])|extra_allowed
    if casing_allowed:allow.add(CASING[s['id']])
    if any(i not in allow and a!=b for i,(a,b) in enumerate(zip(p0,p))):raise AssertionError('Palette protégée')
    off=16+int(s['palettes']['prg_offset_hex'],16);write(off,bytes(p0),bytes(p),'stage_palette')
    rendered=stage_image(n,b''.join(bytes(out[chr0+b*1024:chr0+(b+1)*1024]) for b in final_banks),p)
    mask=(np.asarray(region_mask(s,expanded,preserve,placement=placement).crop((0,0,392,240)))>0).copy()
    for x,y in logo_cells|(banner_ends if fidelity else set()):mask[y*8:y*8+8,x*8:x*8+8]=True
    actual=np.asarray(rendered.crop((0,0,392,240)),dtype=float);original_rgb=np.asarray(ref.crop((0,0,392,240)),dtype=float)
    def stats(v,m):
        rmse=float(np.sqrt(np.mean((v[m]-target_original[m])**2)))
        return round(rmse,2)
    report={'editable_tiles':len(full_cells),'high_fidelity':fidelity,'private_chr_banks':final_banks[2:] if fidelity else [],'crowd_source_crop':crowdpos,'crowd_strategy':options.get('crowd_strategy','strip'),'tile_refine':options.get('tile_refine','none'),'layout_refine':options.get('layout_refine',0),'scenery_priority':sp,'scenery_sharp':ss,'crowd_locked_tiles':len(crowd_locked) if fidelity else 0,'casing_art_tiles':len(logo_cells),'changed_chr_tiles':changes,'rle_optimized_segments':optimized,'attribute_fallbacks':attribute_fallbacks,'palette':[f'{x:02x}' for x in p],
            'rmse_editable':stats(actual,mask),'rmse_original_editable':stats(original_rgb,mask),'rmse_full':stats(actual,np.ones(mask.shape,bool)),
            'rmse_original_full':stats(original_rgb,np.ones(mask.shape,bool)),
            'editable_area_pct':round(100*float(mask.mean()),1),'runtime_rewritten_tiles':dynamic_count,'preserve_animated':preserve,'extended_casing':bool(casing_allowed),'visible_size':[392,240],'placement':placement}
    return bytes(out),rules,report,target_im
