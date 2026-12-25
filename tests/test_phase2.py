"""Gate 2 strict binary and real FCEUX screenshot validation."""
import sys,json,copy,tempfile,unittest
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from common import *
from stage_assets import *
from stage_codec import encode_chunk
from apply_stages import apply
from patch_gen import diff,ips,apply_ips
from inventory_stages import maps
ROM=SOURCE.read_bytes();CFG=json.loads((ROOT/"workspace/stage_layout.json").read_text())
class Gate2(unittest.TestCase):
    def apply_cfg(self,j):
        with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
            p=Path(tmp)/"stages.json";dump_json(p,j);return apply(ROM,ROM,p)
    def test_original_unchanged(self):
        self.assertEqual(ROM,(ROOT/"original.nes").read_bytes())
        b,r=self.apply_cfg(CFG);self.assertEqual(b,ROM);self.assertEqual(r,[])
    def test_13_exact_stage_streams(self):
        for s in CFG["stages"]:
            for i in s["stage_indices"]:
                with self.subTest(stage=i):
                    ch,nt,_,written=maps(i)
                    self.assertEqual(nt,bytes.fromhex(s["nametable"]["decoded_hex"]))
                    self.assertEqual(written,s["nametable"]["ppu_bytes_exactly_verified"])
                    for c in ch:self.assertEqual(encode_chunk(c,bytes.fromhex(c["decoded_hex"])),bytes.fromhex(c["encoded_hex"]))
    def test_vs_mode_matches(self):
        for i in range(6):
            v=(ROOT/f"workspace/traces/p2_vs_match_{i}_match_vram.bin").read_bytes()
            ram=(ROOT/f"workspace/traces/p2_vs_match_{i}_match_ram.bin").read_bytes()
            s=CFG["stages"][i];self.assertEqual(ram[0x54],i);self.assertEqual(v[0x2000:0x2800],bytes.fromhex(s["nametable"]["decoded_hex"]))
            self.assertIn(v[0x3f00:0x3f10].hex(),[p["hex"] for p in s["palettes"]["variants"]])
    def test_every_venue_name(self):
        for i in range(6):
            with self.subTest(stage=i):
                c=copy.deepcopy(CFG);c["stages"][i]["name"]["new"]="QUEBEC"
                b,r=self.apply_cfg(c);self.assertTrue(r);self.assertTrue(all(a["category"]=="stage_name" for a in r))
                self.assertEqual(b,apply_ips(ROM,ips(ROM,b,diff(ROM,b,r))))
    def test_bad_name(self):
        c=copy.deepcopy(CFG);c["stages"][0]["name"]["new"]="TROP LONG POUR CARTE"
        with self.assertRaises(ValueError):self.apply_cfg(c)
    def test_locked_palette(self):
        c=copy.deepcopy(CFG);c["stages"][0]["palettes"]["new_16_bytes_hex"][0]="01"
        with self.assertRaises(ValueError):self.apply_cfg(c)
    def test_locked_metadata(self):
        c=copy.deepcopy(CFG);c["stages"][0]["safe_chr_tiles"][0]["chr_file_offset_hex"]="0x0"
        with self.assertRaises(ValueError):self.apply_cfg(c)
    def test_protected_image(self):
        with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
            p=Path(tmp)/"invalid.png";im=Image.new("RGBA",(512,240));im.paste((255,255,255,255),(8,136,16,144));im.save(p)
            c=copy.deepcopy(CFG);c["stages"][0]["edit_mode"]="full_nametable";c["stages"][0]["custom_asset_png"]=str(p.relative_to(ROOT))
            with self.assertRaises(ValueError):self.apply_cfg(c)
    def test_image_dimensions(self):
        with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
            p=Path(tmp)/"invalid.png";Image.new("RGB",(100,100)).save(p)
            c=copy.deepcopy(CFG);c["stages"][0]["edit_mode"]="full_nametable";c["stages"][0]["custom_asset_png"]=str(p.relative_to(ROOT))
            with self.assertRaises(ValueError):self.apply_cfg(c)
    def compare(self,i,tag):
        s=next(s for s in CFG["stages"] if i in s["stage_indices"]);total=0
        for p in s["proof_views"][str(i)]:
            view=p["view"];scroll=p["scroll_x"]
            a=Image.open(ROOT/f"build/screenshots/p2_stage_{i}/{view}.png").convert("RGB")
            b=Image.open(ROOT/f"build/screenshots/{tag}/{view}.png").convert("RGB")
            for k,(x,y) in enumerate(zip(a.getdata(),b.getdata())):
                if x!=y:
                    total+=1
                    self.assertFalse(protected((k%256+scroll)//8,k//256//8),(i,view,k))
        return total
    def test_all_nine_decor_groups_pixels(self):
        for s in CFG["stages"]:
            i=s["stage_indices"][0]
            with self.subTest(stage=i):self.assertGreater(self.compare(i,f"p2_all_{i}"),0)
    def test_demo_name_palette_chr_pixels(self):
        self.assertGreater(self.compare(4,"p2_demo_la"),0)
        self.assertEqual(self.compare(5,"p2_demo_hawaii"),0)
    def test_full_nametable_pixels(self):
        self.assertGreater(self.compare(0,"p2_demo_full"),0)
        self.assertGreater(self.compare(2,"p2_demo_full_art"),0)
    def test_vs_renamed_text(self):
        for tag,i,name in [("p2_demo_vs",4,"NANTES"),("p2_demo_vs",5,"QUEBEC"),("p2_demo_extra_vs",0,"QUEBEC")]:
            v=(ROOT/f"workspace/traces/{tag}_s{i}_vram.bin").read_bytes()
            self.assertEqual(v[0x2000+9*32+18:0x2000+9*32+29],bytes(63 if c==" " else ord(c)-65 for c in name.ljust(11)))
    def test_demo_patches(self):
        for tag in ["phase2_demo","phase2_font_demo","phase2_full_demo","phase2_full_art_demo","phase2_all_groups"]:
            p=ROOT/"build"/tag;q=(p/"patched.nes").read_bytes();r=json.loads((p/"diff_report.json").read_text())
            self.assertEqual(q,apply_ips(ROM,(p/"patch.ips").read_bytes()))
            self.assertEqual(sum(a!=b for a,b in zip(ROM,q)),r["total_bytes_changed"])
            self.assertEqual(q[:16],ROM[:16]);self.assertTrue(r["code_logic_untouched_verified"])
    def test_full_art_has_chr_and_rle(self):
        r=json.loads((ROOT/"build/phase2_full_art_demo/diff_report.json").read_text())
        self.assertTrue({"stage_nametable","stage_chr"}<={x["category"] for x in r["modified_ranges"]})
if __name__=="__main__":unittest.main(verbosity=2)
