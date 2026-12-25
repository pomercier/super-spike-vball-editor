"""Gate 3 FCEUX evidence and strict editor invariants."""
import sys,json,copy,tempfile,unittest,re
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from common import *
from apply_map import apply,load_current
from apply_chr import apply_chr
from stage_codec import encode_exact_extended,decode_stream
from patch_gen import diff,ips,apply_ips
R=SOURCE.read_bytes();M=json.loads((ROOT/"workspace/map_layout.json").read_text())
class Gate3(unittest.TestCase):
    def apply_cfg(self,c):
        with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
            p=Path(tmp)/"maps.json";dump_json(p,c);return apply(R,R,p)
    def test_source_roundtrip(self):
        self.assertEqual(R,(ROOT/"original.nes").read_bytes());q,r=self.apply_cfg(M);self.assertEqual(q,R);self.assertEqual(r,[])
    def test_screen_groups_and_loaders(self):
        self.assertEqual(len(M["groups"]),12);self.assertEqual(len(M["cursor_positions"]),50)
        for g in M["groups"]:
            for c in g["contexts"]:
                nt,_,_=load_current(R,c);self.assertEqual(nt,bytes.fromhex(c["nametable_hex"]))
    def test_extended_encoder(self):
        source=bytes([1,2,3,4])*100;raw=encode_exact_extended(source,6)
        q,pk=decode_stream(raw+b"\0\0\0",0x8000,[0,1,2,3])
        self.assertEqual(q,source);self.assertEqual(len(raw),6)
    def test_all_state_confirmations(self):
        for tag,which in [("p3_all_states_original",1),("p3_all_states_demo",1),("p3_all_states_original_p2",2),("p3_all_states_demo_p2",2)]:
            text=(ROOT/f"workspace/traces/{tag}_smoke.txt").read_text()
            found=re.findall(r"CHECK (\d+)/(\d+) => (\d+)/(\d+) stage=(\d+) MATCH_OK",text)
            self.assertEqual(len(found),50,tag)
            self.assertEqual({int(a[which-1]) for a in found},set(range(50)))
            self.assertTrue(all(a==c and b==d and s=="0" for a,b,c,d,s in found))
    def test_cursor_positions(self):
        for i in range(50):
            original=(ROOT/f"workspace/traces/p3_all_states_original_p1_state_{i:02d}_ram.bin").read_bytes()
            demo=(ROOT/f"workspace/traces/p3_all_states_demo_p1_state_{i:02d}_ram.bin").read_bytes()
            self.assertEqual(original[0x200:0x208],demo[0x200:0x208])
            # P2 cursor positions independently verified for all affiliations.
            p2=(ROOT/f"workspace/traces/p3_all_states_demo_p2_p2_state_{i:02d}_ram.bin").read_bytes()
            p2orig=(ROOT/f"workspace/traces/p3_all_states_original_p2_p2_state_{i:02d}_ram.bin").read_bytes()
            self.assertEqual(p2orig[0x200:0x208],p2[0x200:0x208])
            pos=M["cursor_positions"][str(i)];v=(ROOT/f"workspace/traces/p3_cursor_visible_p1_state_{i:02d}_ram.bin").read_bytes()
            self.assertEqual((v[0x203],v[0x200]),(pos["x"],pos["y"]))
            self.assertEqual(R[16+int(pos["prg_offset_hex"],16):16+int(pos["prg_offset_hex"],16)+2],bytes([pos["y"],pos["x"]]))
            self.assertEqual(p2[0x207],pos["x"])
            if p2[0x204]<239:self.assertEqual(p2[0x204],pos["y"])
    def compare(self,a,b,rect,scroll=0):
        a=Image.open(ROOT/f"build/screenshots/{a}.png").convert("RGB");b=Image.open(ROOT/f"build/screenshots/{b}.png").convert("RGB")
        x,y,w,h=rect;changed=0
        for i,(p,q) in enumerate(zip(a.getdata(),b.getdata())):
            if p!=q:
                changed+=1
                px=(i%256+scroll)%256;py=i//256
                self.assertTrue(x*8<=px<(x+w)*8 and y*8<=py<(y+h)*8,(rect,scroll,px,py))
        return changed
    def test_map_protected_pixels(self):
        rect=M["groups"][0]["rect_tiles"]
        for i in range(50):
            a=f"p3_all_states_original/p1_state_{i:02d}";b=f"p3_all_states_demo/p1_state_{i:02d}"
            self.assertGreater(self.compare(a,b,rect),0)
        for i in range(5):
            self.assertGreater(self.compare(f"p2_stage_{i}/intro",f"p3_circuit_{i}/intro",rect),0)
    def test_all_portraits_and_illustrations(self):
        for g in M["groups"][1:]:
            c=g["contexts"][0];tag,n=c["id"].rsplit("_",1)
            demo="p3_all_portraits" if g["id"].startswith("portrait") else "p3_all_intro_"+g["id"].split("_")[1]
            self.assertGreater(self.compare(f"{tag}/{n}",f"{demo}/{n}",g["rect_tiles"],c["scroll_x"]),0)
    def test_palette_demo(self):
        v=(ROOT/"workspace/traces/p3_palette_map_states_vram.bin").read_bytes()
        self.assertEqual(v[0x3f05],0x35)
        self.assertGreater(self.compare("p3_state_probe/states","p3_palette_map/states",M["groups"][0]["rect_tiles"]),0)
    def test_protected_palette_rejected(self):
        c=copy.deepcopy(M);p=c["groups"][0]["palette_records"][0];v=bytearray.fromhex(p["new_hex"]);v[0]=2;p["new_hex"]=v.hex()
        with self.assertRaises(ValueError):self.apply_cfg(c)
    def test_protected_image_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
            p=Path(tmp)/"bad.png";im=Image.new("RGBA",(256,240));im.paste((255,0,0,255),(8,8,16,16));im.save(p)
            c=copy.deepcopy(M);g=c["groups"][0];g["edit_mode"]="full_nametable";g["custom_asset_png"]=str(p.relative_to(ROOT))
            with self.assertRaises(ValueError):self.apply_cfg(c)
    def test_metadata_tamper_rejected(self):
        c=copy.deepcopy(M);c["groups"][0]["safe_tiles"][0]["chr_file_offset_hex"]="0x10"
        with self.assertRaises(ValueError):self.apply_cfg(c)
    def test_all_expert_banks_are_addressable(self):
        changes={}
        for i in range(128):
            off=131088+i*1024;v=bytearray(R[off:off+16]);v[0]^=0xff;changes[str(i*64)]=v.hex()
        q,r=apply_chr(R,R,changes,True)
        self.assertEqual(q[:131088],R[:131088]);self.assertEqual(len(r),128)
        self.assertEqual(q,apply_ips(R,ips(R,q,diff(R,q,r))))
        with self.assertRaises(ValueError):apply_chr(R,R,changes,False)
    def test_demo_ips(self):
        for n in ["phase3_demo","phase3_all_groups","phase3_combined","phase3_palette_demo"]:
            p=ROOT/"build"/n;b=(p/"patched.nes").read_bytes();r=json.loads((p/"diff_report.json").read_text())
            self.assertEqual(b,apply_ips(R,(p/"patch.ips").read_bytes()));self.assertEqual(sum(x!=y for x,y in zip(R,b)),r["total_bytes_changed"])
if __name__=="__main__":unittest.main(verbosity=2)
