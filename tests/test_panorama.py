"""Panorama API, compression and protection regressions."""
import unittest,sys,base64,io,json,csv
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'web_editor'))
from server import app,SHA,STAGES,ORIGINAL,stage_preview
from panorama_fit import fit_target,get_profile,region_mask,CASING
from stage_assets import tile_addr,pal_index
from common import decode_tile
from patch_gen import apply_ips
def data(im):
    b=io.BytesIO();im.save(b,format='PNG');return 'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()
class PanoramaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c=app.test_client()
        cls.noise=data(Image.fromarray(np.random.default_rng(42).integers(0,256,(240,392,3),dtype=np.uint8)))
    def project(self,id='los_angeles',options=None,img=None):
        return {'source_sha256':SHA,'stages':{id:{'mode':'panorama','image_kind':'panorama','image':img or self.noise,'panorama_options':options or {}}}}
    def compile(self,p):
        r=self.c.post('/api/compile',json=p);self.assertEqual(r.status_code,200,r.json)
        j=r.json;rom=base64.b64decode(j['rom'])
        self.assertEqual(apply_ips(ORIGINAL,base64.b64decode(j['patch'])),rom)
        self.assertTrue(j['report']['code_logic_untouched_verified'])
        self.assertEqual(len(rom),len(ORIGINAL))
        return rom,j['report']
    def test_all_nine_complex_images(self):
        optimized=0
        for id in STAGES:
            with self.subTest(stage=id):
                rom,report=self.compile(self.project(id))
                m=report['panoramas'][id];optimized+=m['rle_optimized_segments']
                self.assertLess(m['rmse_editable'],m['rmse_original_editable'])
                # No changes outside the verified strict mask (even palette).
                old=np.asarray(stage_preview(ORIGINAL,STAGES[id]))[:,:392]
                new=np.asarray(stage_preview(rom,STAGES[id]))[:,:392]
                mask=np.asarray(region_mask(STAGES[id]))[:,:392]>0
                self.assertTrue(np.array_equal(old[~mask],new[~mask]),id)
        self.assertGreater(optimized,0)
    def test_determinism_and_preview(self):
        p=self.project(options={'expanded':True})
        a,ra=self.compile(p);b,rb=self.compile(p);self.assertEqual(a,b);self.assertEqual(ra,rb)
        r=self.c.post('/api/preview',json={'project':p,'kind':'stage','id':'los_angeles'})
        self.assertEqual(r.status_code,200,r.json)
        self.assertEqual(r.json['report'],ra)
        for field,size in [('target',(392,240)),('image',(512,240))]:
            im=Image.open(io.BytesIO(base64.b64decode(r.json[field].split(',')[1])))
            self.assertEqual(im.size,size)
        self.assertEqual(self.c.get('/api/resource/stage/los_angeles/panorama-mask').status_code,200)
    def test_expanded_la_profile(self):
        s=STAGES['los_angeles'];old,_=get_profile(s);new,_=get_profile(s,True)
        extra=new-old;self.assertEqual(len(extra),12)
        # Dynamic nametable addresses during both captured match modes do
        # not include the new strips. Ignore initial load at the VS boot.
        for tag,frame in [('p2_stage_4',889),('p2_vs_match_4',1300)]:
            writes=set()
            with (ROOT/'workspace/traces'/f'{tag}_ppu.csv').open() as f:
                for r in csv.DictReader(f):
                    if r['reg']=='2007' and int(r['frame'])>=frame:writes.add(int(r['ppu_candidate']))
            self.assertFalse({0x2000+tile_addr(*v) for v in extra}&writes)
        for view in ['center','view1','view2','view3','view4']:
            v=(ROOT/'workspace/traces'/f'p2_stage_4_{view}_vram.bin').read_bytes();nt=v[0x2000:0x2800]
            for y in range(14,30):
                for x in range(49):
                    if pal_index(nt,x,y)==CASING['los_angeles']//4:
                        t=nt[tile_addr(x,y)]
                        self.assertNotIn(CASING['los_angeles']%4,decode_tile(v[t*16:t*16+16]))
    def test_preserve_animated(self):
        from panorama_fit import RUNTIME
        s=STAGES['los_angeles']
        cells,_=get_profile(s,False,True)
        self.assertFalse(cells&set(map(tuple,RUNTIME['stages']['los_angeles'])))
        rom,report=self.compile(self.project(options={'preserve_animated':True}))
        m=report['panoramas']['los_angeles']
        self.assertEqual(m['runtime_rewritten_tiles'],75);self.assertTrue(m['preserve_animated'])
        old=np.asarray(stage_preview(ORIGINAL,s))[:,:392];new=np.asarray(stage_preview(rom,s))[:,:392]
        mask=np.asarray(region_mask(s,False,True))[:,:392]>0
        self.assertTrue(np.array_equal(old[~mask],new[~mask]))
    def test_actual_emulator_route(self):
        import shutil
        if not shutil.which('fceux'):self.skipTest('FCEUX absent')
        p=json.loads((ROOT/'build/panorama/project.json').read_text())
        r=self.c.post('/api/stage-emulator',json={'project':p,'id':'los_angeles'})
        self.assertEqual(r.status_code,200,r.json)
        self.assertTrue(r.json['stage_fixture']);self.assertEqual(len(r.json['score']),2)
        self.assertGreater(sum(r.json['score']),0)
        for image in r.json['captures'].values():
            self.assertEqual(Image.open(io.BytesIO(base64.b64decode(image.split(',')[1]))).size,(256,240))
    def test_high_fidelity_data_only_and_isolation(self):
        from panorama_fit import LA_AUDIT,la_logo_cells
        from stage_codec import decode_stream
        from common import sha256
        # Original fixture data from prior source-independent test, not a
        # copied commercial image.
        from validate_panorama import make_fixture
        p=self.project(options={'expanded':True,'high_fidelity':True,'fidelity_palette':'garden','resampling':'area'},img=data(make_fixture()))
        rom,report=self.compile(p);m=report['panoramas']['los_angeles']
        self.assertEqual(m['private_chr_banks'],[122,123]);self.assertEqual(m['casing_art_tiles'],48)
        a=16+LA_AUDIT['table_prg_offset'];self.assertEqual(rom[a:a+2],bytes([122,123]))
        for b in (4,10):
            i=131088+b*1024;self.assertEqual(rom[i:i+1024],ORIGINAL[i:i+1024])
        # Runtime and static table must describe the exact same panel IDs.
        s=STAGES['los_angeles'];nt=bytearray(2048);root=True
        for c in s['nametable']['streams']:
            if root:
                dst=int(c['ppu_offset_hex'],16);plain,_=decode_stream(rom[16:131088],int(c['cpu_pointer_hex'],16),[2,3,14,15],dst)
                nt[dst-0x2000:dst-0x2000+len(plain)]=plain
            root=bytes.fromhex(c['chain_hex'])[2]==0
        a=16+LA_AUDIT['restore_prg_offset'];old=ORIGINAL[a:a+120]
        for i in range(120):
            xy=(20+i%10,10+i//10)
            self.assertEqual(rom[a+i],nt[tile_addr(*xy)] if xy in la_logo_cells(s) else old[i])
        a=16+LA_AUDIT['attr_restore_prg_offset']
        self.assertEqual(rom[a:a+6],bytes(nt[x-0x2000] for x in LA_AUDIT['attr_restore_ppu_addresses']))
        # Independent venues' static renders remain exactly identical.
        for ident,s in STAGES.items():
            if ident!='los_angeles':self.assertEqual(stage_preview(ORIGINAL,s).tobytes(),stage_preview(rom,s).tobytes(),ident)
        self.assertEqual(rom[:16],ORIGINAL[:16])
        self.assertEqual(self.c.get('/api/resource/stage/los_angeles/panorama-mask-fidelity').status_code,200)
    def test_high_fidelity_rejects_invalid_scope(self):
        for ident,opts in [('daytona',{'high_fidelity':True,'expanded':True}),('los_angeles',{'high_fidelity':True}),('los_angeles',{'high_fidelity':True,'expanded':True,'preserve_animated':True})]:
            r=self.c.post('/api/compile',json=self.project(ident,opts));self.assertEqual(r.status_code,400)
    def test_bad_options(self):
        for opts in ({'expanded':'yes'},{'crop':[1,2,3,30]},{'trim':1},{'auto_palette':None},{'resampling':'bad'},{'preserve_animated':'no'}):
            with self.subTest(opts=opts):
                r=self.c.post('/api/compile',json=self.project(options=opts));self.assertEqual(r.status_code,400)
    def test_border_and_full_scene_alignment(self):
        im=Image.new('RGB',(400,248),'black');im.paste((10,120,230),(4,4,396,244))
        ref=Image.new('RGB',(512,240),'white')
        a=fit_target(im,ref,True)
        self.assertEqual(a.size,(392,240));self.assertEqual(a.getpixel((0,0)),(10,120,230));self.assertEqual(a.getpixel((391,239)),(10,120,230))
    def test_backdrop_uses_the_whole_strip_and_protects_the_rest(self):
        stage = STAGES['los_angeles']
        source = Image.new('RGB', (1, 1), (60,188,252))
        ref = Image.open(ROOT / stage['reference_png']).convert('RGB')
        target = fit_target(source, ref, placement='backdrop')
        self.assertEqual(target.getpixel((391,71)), (60,188,252))
        self.assertEqual(target.crop((0,72,392,240)).tobytes(), ref.crop((0,72,392,240)).tobytes())
        rom, report = self.compile(self.project(options={
            'placement':'backdrop', 'expanded':True, 'high_fidelity':True,
        },img=data(source)))
        self.assertTrue(report['panoramas']['los_angeles']['preserve_animated'])
        before = np.asarray(stage_preview(ORIGINAL, stage))
        after = np.asarray(stage_preview(rom, stage))
        mask = np.asarray(region_mask(stage, placement='backdrop')) > 0
        self.assertTrue(np.array_equal(before[~mask], after[~mask]))
        self.assertTrue(np.any(before[mask] != after[mask]))
if __name__=='__main__':unittest.main(verbosity=2)
