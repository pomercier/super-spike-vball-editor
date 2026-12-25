"""Binary safety and visual proof assertions for Gate 1."""
from pathlib import Path
import json,sys,unittest,copy,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from common import ROOT,SOURCE,sha256
from apply_teams import apply
from patch_gen import diff,ips,apply_ips
from inventory_teams import FONT,word_tiles
from PIL import Image,ImageChops
ORIG=SOURCE.read_bytes()
CFG=json.loads((ROOT/"workspace/team_layout.json").read_text())
class TestPhase1(unittest.TestCase):
    def apply_cfg(self,c):
        with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
            p=Path(tmp)/"x.json";p.write_text(json.dumps(c));return apply(ORIG,p)
    def test_source_unchanged(self):
        self.assertEqual(ORIG,(ROOT/"original.nes").read_bytes())
        q,r=self.apply_cfg(CFG);self.assertEqual(q,ORIG);self.assertEqual(r,[])
    def test_each_editable_entry(self):
        for t in CFG["teams"]:
            if not t["occurrences"] and "affiliation_id" not in t:continue
            with self.subTest(team=t["id"]):
                c=copy.deepcopy(CFG)
                v=next(x for x in c["teams"] if x["id"]==t["id"])
                v["new_display_name"]="A / A" if t["category"]=="playable" else "A"
                q,r=self.apply_cfg(c);report=diff(ORIG,q,r)
                self.assertGreater(report["total_bytes_changed"],0)
                self.assertEqual(ORIG[131088:],q[131088:])
                self.assertEqual(q,apply_ips(ORIG,ips(ORIG,q,report)))
    def test_invalid_character(self):
        c=copy.deepcopy(CFG);c["teams"][0]["new_display_name"]="ÉRIC / MURPHY"
        with self.assertRaises(ValueError):self.apply_cfg(c)
    def test_overflow(self):
        c=copy.deepcopy(CFG);c["teams"][0]["new_display_name"]="TOOLONG / MURPHY"
        with self.assertRaises(ValueError):self.apply_cfg(c)
    def test_metadata_tamper(self):
        c=copy.deepcopy(CFG);c["teams"][0]["occurrences"][0]["window"]["prg_offset_hex"]="0x0"
        with self.assertRaises(ValueError):self.apply_cfg(c)
    def test_unauthorized_diff(self):
        q=bytearray(ORIG);q[100]^=1
        with self.assertRaises(ValueError):diff(ORIG,q,[])
    def test_visual_vram(self):
        tr=ROOT/"workspace/traces"
        for original,patched,fields in [
            ("team_scan_t0","phase1_demo_player_team_select",[(0x24b1,bytes(FONT[i] for i in "PIERRE")),(0x24d1,bytes(FONT[i] for i in "MARC  "))]),
            ("opponent_5_intro","phase1_demo_opponent_intro",[(0x22ce,word_tiles("SPAIN",0x9f)[0]+b"\x9f"),(0x22ee,word_tiles("SPAIN",0x9f)[1]+b"\x9f")])]:
            a=(tr/f"{original}_vram.bin").read_bytes();b=(tr/f"{patched}_vram.bin").read_bytes()
            expected=bytearray(a)
            for addr,values in fields:
                for mirror in (0,0x800,0x1000,0x1800):expected[addr+mirror:addr+mirror+len(values)]=values
            self.assertEqual(bytes(expected),b)
    def test_all_affiliations(self):
        self.assertEqual(len(CFG["affiliations"]),50)
        self.assertTrue(all(a["selectable_verified"] for a in CFG["affiliations"]))
        for a in CFG["affiliations"]:
            v=(ROOT/f"workspace/traces/{a['proof_trace']}_vram.bin").read_bytes()
            dst=0x2000+a["proof_nametable_row"]*32+12
            self.assertEqual(v[dst:dst+14],bytes.fromhex(a["original_hex"])[:-1])
    def test_match_pixels_identical(self):
        for group in ("player","opponent"):
            for n in ("match","active"):
                a=Image.open(ROOT/f"build/screenshots/phase1_baseline_{group}/{n}.png").convert("RGB")
                b=Image.open(ROOT/f"build/screenshots/phase1_demo_{group}/{n}.png").convert("RGB")
                self.assertIsNone(ImageChops.difference(a,b).getbbox())
    def test_victory_oam(self):
        # Glyph tile pairs verified directly by screenshot and captured OAM.
        for trace,expected in [("phase1_demo_victory_p900",[(0xe1,0xf1),(0xc2,0xd2),(0xff,0xff)]),("phase1_demo_opponent_award_p480",[(0xc4,0xd4),(0xe3,0xf3),(0xcf,0xdf)])]:
            b=(ROOT/f"workspace/traces/{trace}_ram.bin").read_bytes()
            for i,pair in enumerate(expected):
                self.assertEqual((b[0x205+8*i],b[0x201+8*i]),pair)
    def test_demo_diff(self):
        p=ROOT/"build/phase1_demo"
        d=json.loads((p/"diff_report.json").read_text())
        q=(p/"patched.nes").read_bytes();self.assertEqual(d["total_bytes_changed"],sum(a!=b for a,b in zip(ORIG,q)))
        self.assertEqual(q,apply_ips(ORIG,(p/"patch.ips").read_bytes()))
if __name__=="__main__":unittest.main(verbosity=2)
