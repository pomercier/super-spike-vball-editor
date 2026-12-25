"""Prepare a user-provided picture for the constrained NES background importer.
No ROM is written. A proposed overlay and optional dry-run report are produced.
"""
from common import *
from stage_assets import *
from PIL import ImageOps
import argparse,tempfile,copy
from apply_stages import apply
from patch_gen import diff
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("stage");ap.add_argument("image",type=Path);ap.add_argument("output",type=Path)
    ap.add_argument("--region",nargs=4,type=int,metavar=("X","Y","W","H"),default=[0,0,392,112])
    ap.add_argument("--mode",choices=["full_nametable","tile_swap"],default="full_nametable")
    ap.add_argument("--check",action="store_true")
    a=ap.parse_args();out=a.output.resolve()
    if not out.is_relative_to(ROOT) or out.suffix.lower()!=".png":raise ValueError("Sortie PNG dans le projet requise")
    if out.exists():raise FileExistsError("Le fichier de sortie existe déjà; choisir un autre nom")
    j=json.loads((ROOT/"workspace/stage_layout.json").read_text());s=next((x for x in j["stages"] if x["id"]==a.stage),None)
    if s is None:raise ValueError("Terrain inconnu")
    x,y,w,h=a.region
    if min(x,y)<0 or min(w,h)<=0 or any(v%8 for v in a.region) or x+w>512 or y+h>240:raise ValueError("Région alignée sur 8 pixels, à l'intérieur de 512×240")
    src=Image.open(a.image).convert("RGB")
    picture=ImageOps.fit(src,(w,h),method=Image.Resampling.LANCZOS)
    overlay=Image.new("RGBA",(512,240));overlay.paste(picture,(x,y))
    mask=Image.open(ROOT/s["editable_mask_png"]).convert("L")
    alpha=overlay.getchannel("A")
    from PIL import ImageChops
    overlay.putalpha(ImageChops.multiply(mask,alpha))
    out.parent.mkdir(parents=True,exist_ok=True);overlay.save(out)
    print(f"Overlay {out.relative_to(ROOT)} : {sum(1 for p in overlay.getchannel('A').getdata() if p)//64} tuiles de 8×8, zones protégées transparentes.")
    if a.check:
        j=copy.deepcopy(j);s=next(x for x in j["stages"] if x["id"]==a.stage)
        s["edit_mode"]=a.mode;s["custom_asset_png"]=str(out.relative_to(ROOT))
        with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
            p=Path(tmp)/"stages.json";dump_json(p,j)
            rom=SOURCE.read_bytes()
            try:
                patched,rules=apply(rom,rom,p);report=diff(rom,patched,rules)
            except ValueError as e:raise SystemExit(f"Overlay créé mais import refusé : {e}. Réduire la région, simplifier le motif ou choisir tile_swap.")
            print(f"Validation sans écriture ROM : {report['total_bytes_changed']} octets; contraintes 2bpp, palettes et RLE respectées.")
if __name__=="__main__":main()
