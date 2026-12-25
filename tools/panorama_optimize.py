"""Bounded deterministic search over real, legal NES conversions."""
from __future__ import annotations
import json
import numpy as np
from PIL import Image
from common import ROOT
from panorama_fit import panorama, fit_target, region_mask, get_profile, RUNTIME


def scenery_mask(target, editable):
    """Emphasize the shapes in the upper band over its dominant sky color."""
    band = editable.copy()
    band[72:] = False
    if not band.any():
        return band, band
    colors, counts = np.unique((target[band] // 24).astype(np.uint8), axis=0, return_counts=True)
    dominant = colors[counts.argmax()]
    background = np.median(target[band][(target[band] // 24 == dominant).all(1)], axis=0)
    foreground = band & (np.linalg.norm(target - background, axis=2) > 70)
    return band, foreground


def image_metrics(actual,target,mask,goal='balanced'):
    a=np.asarray(actual.crop((0,0,392,240)),dtype=np.float32)
    b=np.asarray(target,dtype=np.float32)
    e=(a-b)**2
    # Give small, high-contrast features and chromatic accuracy more influence
    # than endless flat sky pixels. Compare all candidates to the same target.
    mag=lambda x:np.mean(np.abs(x),axis=2)
    grad=np.zeros(mask.shape,np.float32)
    ga=np.zeros(mask.shape,np.float32)
    for axis in (0,1):
        sl=[slice(None)]*2;sl[axis]=slice(1,None)
        grad[tuple(sl)]+=mag(np.diff(b,axis=axis))
        ga[tuple(sl)]+=mag(np.diff(a,axis=axis))
    chroma=lambda x:x-x.mean(2,keepdims=True)
    chroma_error=((chroma(a)-chroma(b))**2).mean(2)
    # Contour strength, not an incentive to invent overly busy dither.
    contour=(ga-grad)**2
    w=1+np.minimum(grad/100,1.5)
    # Separate hues into bins, so a small saturated landmark cannot be
    # sacrificed to an ocean of blue/neutral pixels. In particular a gray
    # approximation of a warm source object is not a satisfactory match.
    r,g,bl=b.transpose(2,0,1)
    hue=np.floor(((np.arctan2(np.sqrt(3)*(g-bl),2*r-g-bl)+np.pi)/(2*np.pi))*12).astype(int)%12
    saturated=(b.max(2)-b.min(2)>42)&mask
    hue_losses=[]
    error=e.mean(2)+1.25*chroma_error+.16*contour
    for k in range(12):
        m=saturated&(hue==k)
        if m.sum()>=max(24,mask.sum()*.002):
            hue_losses.append(float(error[m].mean()))
    normal=float(np.sum(w[mask]*error[mask])/w[mask].sum())
    balanced=float(np.mean(hue_losses)) if hue_losses else normal
    # Preserve colors of small landmark groups independently of the crowd.
    # Use the NES stage depth bands and data-derived hue groups, rather than
    # hard-coded object identities or source-specific pixel coordinates.
    collapse=[]
    achroma=a.max(2)-a.min(2)
    y=np.arange(240)[:,None]
    for lo,hi in ((0,72),(72,96),(96,112),(112,240)):
        band=(y>=lo)&(y<hi)
        for k in range(12):
            m=saturated&band&(hue==k)
            if m.sum()>=max(36,mask.sum()*.002):
                collapse.append(float((achroma[m]<28).mean()))
    # A large loss of color in any coherent depth/hue group is conspicuous.
    loss=float(np.mean(sorted(collapse,reverse=True)[:3])) if collapse else 0
    global_loss=.52*normal+.48*balanced+(82*loss)**2
    band,foreground=scenery_mask(b,mask)
    scenery=foreground if foreground.any() else band
    if scenery.any():
        scenery_loss=float(np.average(error[scenery],weights=w[scenery]))
        global_loss=.63*global_loss+.37*scenery_loss
        if goal=='scenery':
            # Keep the overall palette/contour score as a tie-breaker while
            # favoring actual RGB accuracy on the requested small landmarks.
            global_loss=.10*global_loss+.90*float(e[scenery].mean())
    weighted=float(np.sqrt(global_loss))
    rmse=lambda m:round(float(np.sqrt(e[m].mean())),4) if m.any() else None
    return {'score':round(weighted,5),'rmse_editable':rmse(mask),'rmse_full':round(float(np.sqrt(e.mean())),4),
            'rmse_scenery':rmse(band),'rmse_scenery_foreground':rmse(foreground)}

def optimize(original,stage,im,current,render):
    """Search only vetted profiles. Preserve the incumbent as a candidate,
    and never accept illegal compression, palette or shared-area edits."""
    current=dict(current)
    placement = current.get('placement','scene')
    from mmc3_stage_engine import is_mmc3_stage_supported, align_and_resample
    la=stage['id']=='los_angeles' and placement=='scene'
    mmc3_ok=is_mmc3_stage_supported(stage['id']) and placement=='scene'
    goal = current.get('optimization_goal','scenery' if la or placement=='backdrop' else 'balanced')
    if goal not in ('balanced','scenery'):raise ValueError('Priorité de conversion invalide')
    framing={k:current[k] for k in ('trim','crop','placement') if k in current}
    framing['optimization_goal']=goal
    base={**framing,'auto_palette':True,'resampling':'hybrid','preserve_animated':not mmc3_ok,'tile_refine':'pixel'}
    ref=Image.open(ROOT/stage['reference_png']).convert('RGB')
    if mmc3_ok:
        target,_=align_and_resample(im,ref,framing.get('trim',True),framing.get('crop'))
        mask=np.zeros((240,392),dtype=bool)
        for y in range(0,14):
            for x in range(0,49):
                if 20<=x<=29 and 2<=y<=7:continue
                if x in (24,25) and y>=8:continue
                if y in (12,13) and x in (4,45):continue
                mask[y*8:y*8+8,x*8:x*8+8]=True
        for x,y in ((0,14),(1,14),(2,14),(47,14),(48,14),(0,15),(1,15),(2,15),(47,15),(48,15),(0,16),(1,16),(48,16),(0,17),(1,17),(48,17)):
            mask[y*8:y*8+8,x*8:x*8+8]=True
    else:
        target=fit_target(im,ref,framing.get('trim',True),framing.get('crop'),'hybrid',framing.get('placement','scene'))
        mask=np.asarray(region_mask(stage,la,False,la,placement).crop((0,0,392,240)))>0
    candidates=[current]
    animated=bool(get_profile(stage)[0]&set(map(tuple,RUNTIME['stages'][stage['id']])))
    if mmc3_ok:
        hf={**base,'expanded':True,'high_fidelity':True,'preserve_animated':False,'casing_art':True,'crowd_color':True,'crowd_detail':True}
        anim_pref = current.get('animate_crowd', True)
        # Ultimate 4-Band Multi-Split Real-NES MMC3 Engine (256 KiB CHR TLROM, 3 chained HBlank IRQs y=48/72/96, 508 unique tiles/stage, live Band 2 crowd bank-flip)
        candidates += [
            {**hf,'mmc3_split':True,'animate_crowd':anim_pref,'fidelity_palette':p,'resampling':'crisp'}
            for p in ('auto_smart','stadium_metal','scenery','scenery_dark','stadium_indigo','stadium_purple','chromatic','auto')
        ]
    if la:candidates.append({**base,'preserve_animated':True,'expanded':False,'lock_attributes':True})
    if la:
        # Baseline is the proven previous profile. Explore palette partitions
        # first, then search resampling and crowd refinements near the winner.
        candidates+=[{**hf,'fidelity_palette':p,'crowd_refine':2} for p in ('garden','bright','architecture','warm','earth','auto','chromatic','forest','copper','leaf','moss')]
        candidates += [
            {**hf,'fidelity_palette':p,'scenery_priority':priority,'scenery_sharp':sharp,'crowd_refine':3,'layout_refine':1}
            for p,priority,sharp in [
                ('scenery',0,0),('scenery',1,0),('scenery',2,0),('scenery',2,1),('scenery',3,0),
                ('scenery_dark',1,0),('scenery_brown',1,0),('scenery_lime',1,0),
                ('scenery_jade',1,0),('auto',2,0),('chromatic',2,0),
            ]
        ]
        candidates.append({**hf,'fidelity_palette':'garden','tile_refine':'none','crowd_refine':0})
    else:
        candidates += [{**base,'resampling':r,'lock_attributes':lock} for r in ('pixel','area','smooth','hybrid','crisp') for lock in (False,True)]
    candidates.append({**base,'auto_palette':False,'preserve_animated':True,'lock_attributes':True})
    tested=[];rejected=[];seen=set();winner=None
    def evaluate(options):
        nonlocal winner
        key=json.dumps(options,sort_keys=True)
        if key in seen:return
        seen.add(key)
        try:
            rom,_,_,_=panorama(original,original,stage,im,options)
            rendered=render(rom,stage)
            m=image_metrics(rendered,target,mask,goal)
            stable=placement=='backdrop' or not animated or options.get('preserve_animated') is True or options.get('high_fidelity') is True
            record={'options':options,**m,'runtime_stable_profile':stable}
            tested.append(record)
            if stable and (winner is None or m['score']<winner['score']):winner=record
        except (ValueError,AssertionError,TypeError,KeyError,RecursionError) as e:
            rejected.append({'options':options,'reason':str(e) or 'Contrainte de validation violée'})
    for options in candidates:evaluate(options)
    if la and winner is not None:
        # Explore the top two palette families; include conservative and
        # stronger source-strip adjustments. The former winner stays eligible.
        leaders=sorted([r for r in tested if r['options'].get('high_fidelity')],key=lambda x:x['score'])
        shortlist=[]
        for r in leaders:
            p=r['options'].get('fidelity_palette','garden')
            if p not in shortlist:shortlist.append(p)
            if len(shortlist)==2:break
        for pal in shortlist:
            for res in ('pixel','smooth','crisp','area'):
                evaluate({**hf,'fidelity_palette':pal,'resampling':res,'crowd_refine':2})
            for strength in (0,1,3):
                evaluate({**hf,'fidelity_palette':pal,'crowd_refine':strength})
            evaluate({**hf,'fidelity_palette':pal,'crowd_refine':1,'crowd_strategy':'coherent'})
            evaluate({**hf,'fidelity_palette':pal,'crowd_refine':2,'tile_refine':'medoid'})
    if winner is not None:
        # Spend the last passes only on strong real conversions (MMC3 4-band is already lossless RLE).
        shortlist=sorted([r for r in tested if r['runtime_stable_profile'] and not r['options'].get('mmc3_split')],key=lambda r:r['score'])[:2]
        for r in shortlist:
            for passes in (1,2):evaluate({**r['options'],'layout_refine':passes})
    if winner is None:raise ValueError('Aucune conversion compatible avec ce terrain : '+(rejected[0]['reason'] if rejected else 'aucun candidat'))
    # Keep a stable winning configuration suitable for project export/rebuild.
    return winner['options'],target,{'tested':len(tested),'rejected':len(rejected),'winner':winner,
        'incumbent':tested[0] if tested and tested[0]['options']==current else None,
        'ranking':sorted(tested,key=lambda t:t['score']), 'failures':rejected,
        'metric':('Détails au-dessus des gradins, avec contrôle du reste de la scène' if goal=='scenery'
                  else 'RVB, contours, couleurs locales et détails du paysage sur une cible commune')+' (plus bas = mieux)'}
