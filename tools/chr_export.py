"""Lossless indexed tile sheet codec for local inspection/editing."""
from common import *
from PIL import Image
import argparse
GRAY=[0,0,0,85,85,85,170,170,170,255,255,255]
def export_bank(raw, path, cols=16):
    tiles=len(raw)//16
    if len(raw)%16 or tiles%cols: raise ValueError("Dimensions incohérentes")
    im=Image.new("P",(cols*8,tiles//cols*8))
    im.putpalette(GRAY+[0]*(768-len(GRAY)))
    for i in range(tiles):
        tile=Image.new("P",(8,8)); tile.putdata(decode_tile(raw[i*16:(i+1)*16]))
        im.paste(tile,(i%cols*8,i//cols*8))
    im.save(path)
def import_bank(path):
    im=Image.open(path)
    if im.mode!="P" or im.width%8 or im.height%8: raise ValueError("PNG indexé et dimensions multiples de 8 requis")
    return b"".join(encode_tile(list(im.crop((x,y,x+8,y+8)).getdata())) for y in range(0,im.height,8) for x in range(0,im.width,8))
def main():
    raw=(ROOT/"workspace/chr.bin").read_bytes()
    for size in (1024,4096):
        for idx in range(len(raw)//size):
            bank=raw[idx*size:(idx+1)*size]
            path=ROOT/f"assets/chr_sheets/chr_{size//1024}k_{idx:03d}.png"
            export_bank(bank,path); assert import_bank(path)==bank
    print("160 planches exportées; round-trip 2bpp exact")
if __name__=="__main__": main()
