"""HTTP routes via Flask's in-process client: no network listener required."""
import sys,json,unittest,base64,io
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"web_editor"))
from server import app,SHA,ORIGINAL
from patch_gen import apply_ips
class WebEditor(unittest.TestCase):
    def setUp(self):self.c=app.test_client();self.p={"source_sha256":SHA}
    def test_catalog_and_pages(self):
        for url in ["/","/app.js","/style.css","/api/catalog","/api/resource/stage/daytona/ref","/api/resource/screen/map/ref","/api/resource/chr/127/tiles"]:
            r=self.c.get(url);self.assertEqual(r.status_code,200,url);r.close()
        j=self.c.get("/api/catalog").json;self.assertEqual(len(j["stages"]),9);self.assertEqual(len(j["groups"]),12);self.assertEqual(len(j["affiliations"]),50);self.assertEqual(len(j["bank_usage"]),128)
    def test_blank_build_identical(self):
        r=self.c.post("/api/compile",json=self.p);self.assertEqual(r.status_code,200,r.json)
        self.assertEqual(base64.b64decode(r.json["rom"]),ORIGINAL);self.assertEqual(r.json["report"]["total_bytes_changed"],0)
    def test_bad_sha_and_remote_origin(self):
        self.assertEqual(self.c.post("/api/compile",json={"source_sha256":"bad"}).status_code,400)
        self.assertEqual(self.c.get("/api/catalog",headers={"Host":"evil.example"}).status_code,403)
        self.assertEqual(self.c.post("/api/compile",json=self.p,headers={"Origin":"https://evil.example"}).status_code,403)
    def test_combined_project_and_preview(self):
        p=json.loads((ROOT/"build/phase3_combined/project.json").read_text())
        r=self.c.post("/api/compile",json=p);self.assertEqual(r.status_code,200,r.json)
        b=base64.b64decode(r.json["rom"]);patch=base64.b64decode(r.json["patch"]);self.assertEqual(b,apply_ips(ORIGINAL,patch));self.assertEqual(b,(ROOT/"build/phase3_combined/patched.nes").read_bytes())
        for kind,id,dim in [("stage","daytona",(512,240)),("screen","map",(256,240)),("chr","127",(64,64))]:
            r=self.c.post("/api/preview",json={"project":p,"kind":kind,"id":id});self.assertEqual(r.status_code,200,r.json)
            im=Image.open(io.BytesIO(base64.b64decode(r.json["image"].split(",",1)[1])));self.assertEqual(im.size,dim)
    def test_expert_edit(self):
        x=bytearray(ORIGINAL[131088:131104]);x[0]^=1
        p={**self.p,"chr":{"0":x.hex()}}
        self.assertEqual(self.c.post("/api/compile",json=p).status_code,400)
        p["expert"]=True;r=self.c.post("/api/compile",json=p);self.assertEqual(r.status_code,200,r.json);q=base64.b64decode(r.json["rom"])
        self.assertEqual(q[:131088],ORIGINAL[:131088]);self.assertEqual(q[131088:131104],x)
    def test_photo_import(self):
        im=Image.new("RGB",(16,16),(255,255,255));b=io.BytesIO();im.save(b,format="PNG")
        p={**self.p,"screens":{"map":{"image":"data:image/png;base64,"+base64.b64encode(b.getvalue()).decode(),"image_kind":"photo","mode":"full_nametable","region":[32,80,16,16],"detail":2}}}
        r=self.c.post("/api/compile",json=p);self.assertEqual(r.status_code,200,r.json);self.assertGreater(r.json["report"]["total_bytes_changed"],0)
    def test_invalid_image_options(self):
        im=Image.new("RGBA",(128,128));b=io.BytesIO();im.save(b,format="PNG")
        image="data:image/png;base64,"+base64.b64encode(b.getvalue()).decode()
        for opts in ({"mode":"none"},{"image_kind":"unknown"},{"image_kind":"sheet","mode":"full_nametable"}):
            with self.subTest(opts=opts):
                p={**self.p,"screens":{"map":{"image":image,**opts}}}
                self.assertEqual(self.c.post("/api/compile",json=p).status_code,400)
    def test_empty_transparent_drawing_is_noop(self):
        im=Image.new("RGBA",(256,240));b=io.BytesIO();im.save(b,format="PNG")
        p={**self.p,"screens":{"map":{"mode":"full_nametable","image_kind":"overlay","image":"data:image/png;base64,"+base64.b64encode(b.getvalue()).decode()}}}
        r=self.c.post("/api/compile",json=p)
        self.assertEqual(r.status_code,200,r.json)
        self.assertEqual(base64.b64decode(r.json["rom"]),ORIGINAL)
    def test_quebec_map_combined_with_affiliations_and_teams(self):
        """Guardrail: quebec_map combined with prior affiliations/teams edits must never raise Modification interdite."""
        cat=self.c.get("/api/catalog").json
        p={
            **self.p,
            "teams":{"playable_1":{"name":"MARC / LUC"}},
            "affiliations":{"state_01":{"name":"ALABAMA TEST","abbr":"AT"},"state_02":{"name":"ALASKA TEST","abbr":"AK"}},
            "quebec_map":{
                "enabled":True,
                "title":"CHOIX DE RÉGION",
                "default_1p":26,
                "default_2p":30,
                "cities":cat["quebec_preset"]["default_cities"],
            },
        }
        r=self.c.post("/api/compile",json=p)
        self.assertEqual(r.status_code,200,r.json)
        rom=base64.b64decode(r.json["rom"]);patch=base64.b64decode(r.json["patch"])
        self.assertEqual(rom,apply_ips(ORIGINAL,patch))
        self.assertEqual(rom[16+0x1C9CB],26)
        self.assertEqual(rom[16+0x1C9CF],30)
if __name__=="__main__":unittest.main(verbosity=2)
