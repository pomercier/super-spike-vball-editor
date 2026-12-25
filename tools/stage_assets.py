"""NES background rendering, original image import and constraints."""
from common import *
from PIL import Image
PALETTE_PATH=ROOT/"workspace/nes_palette.rgb"
def colors():
    p=PALETTE_PATH.read_bytes()
    if len(p)!=192:raise ValueError("Palette RGB invalid")
    return [tuple(p[i:i+3]) for i in range(0,192,3)]
def tile_addr(x,y):
    return (x//32)*1024+y*32+x%32
def attr_addr(x,y):
    return (x//32)*1024+960+(y//4)*8+(x%32)//4
def attr_shift(x,y):return (y%4//2)*4+(x%4//2)*2
def pal_index(nt,x,y): return (nt[attr_addr(x,y)]>>attr_shift(x,y))&3
def protected(x,y):
    # Tile coords; visible camera extent 0..391, scoreboard and court protected.
    xx=x*8;yy=y*8
    return not ((yy<96 and xx<392 and not (152<=xx<248 and yy>=16)) or (96<=yy<112 and (40<=xx<152 or 248<=xx<352)))
def stage_image(nt,tiles,pal):
    rgb=colors(); out=Image.new("RGB",(512,240))
    for y in range(30):
        for x in range(64):
            t=nt[tile_addr(x,y)];q=pal_index(nt,x,y)
            im=Image.new("RGB",(8,8))
            im.putdata([rgb[pal[q*4+k]&63] for k in decode_tile(tiles[t*16:t*16+16])])
            out.paste(im,(x*8,y*8))
    return out
def nearest_tile(image,pal4):
    rgb=colors();targets=[rgb[v&63] for v in pal4]
    vals=[]
    for pixel in image.convert("RGB").getdata():
        vals.append(min(range(4),key=lambda i:sum((a-b)**2 for a,b in zip(pixel,targets[i]))))
    return encode_tile(vals)
def read_overlay(path):
    im=Image.open(path).convert("RGBA")
    if im.size!=(512,240):raise ValueError("PNG obligatoire 512×240 pixels (2 nametables)")
    return im
