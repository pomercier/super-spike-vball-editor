import unittest,sys,io,base64,copy
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'web_editor'))
from server import app,SHA,ORIGINAL,STAGES,stage_preview
from panorama_fit import region_mask
from patch_gen import apply_ips

def fixture():
    y,x=np.indices((240,392))
    a=np.zeros((240,392,3),np.uint8)
    a[:,:,0]=np.where(y<72,48,202)
    a[:,:,1]=np.where(y<72,145,150)
    a[:,:,2]=np.where(y<72,212,65)
    a[(x//8+y//8)%7==0]=[35,45,60]
    a[20:60,20:80]=[224,90,20]
    a[36:66,250:320]=[16,160,80]
    f=io.BytesIO();Image.fromarray(a).save(f,format='PNG')
    return 'data:image/png;base64,'+base64.b64encode(f.getvalue()).decode()

class ImageReplacementTests(unittest.TestCase):
    def setUp(self):self.c=app.test_client()
    def project(self,id):
        return {'source_sha256':SHA,'stages':{id:{'image_kind':'panorama','mode':'panorama','image':fixture(),'panorama_options':{'preserve_animated':True}}}}
    def test_replacement_allows_independent_venues(self):
        ids=[next(iter(STAGES)),next(k for k in STAGES if k=='exercise' or 'exercise' in k)]
        for id in ids:
            with self.subTest(stage=id):
                p=self.project(id);before=copy.deepcopy(p)
                r=self.c.post('/api/stage-optimize',json={'project':p,'id':id});self.assertEqual(r.status_code,200,r.json)
                j=r.json;self.assertEqual(p,before);o=j['optimization'];self.assertGreaterEqual(o['tested'],2)
                self.assertTrue(o['winner']['runtime_stable_profile'])
                self.assertLessEqual(o['winner']['score'],o['incumbent']['score'])
                p['stages'][id]['panorama_options']=j['options']
                a=self.c.post('/api/compile',json=p);self.assertEqual(a.status_code,200,a.json)
                b=a.json;rom=base64.b64decode(b['rom']);self.assertEqual(apply_ips(ORIGINAL,base64.b64decode(b['patch'])),rom)
                self.assertTrue(b['report']['code_logic_untouched_verified'])
                self.assertEqual(b['report'],j['report'])
                old=np.asarray(stage_preview(ORIGINAL,STAGES[id]))[:,:392]
                new=np.asarray(stage_preview(rom,STAGES[id]))[:,:392]
                mask=np.asarray(region_mask(STAGES[id],False,j['options'].get('preserve_animated',False)))[:,:392]>0
                self.assertTrue(np.array_equal(old[~mask],new[~mask]))
    def test_rejects_missing_image_and_bad_hash(self):
        for p in ({'source_sha256':SHA,'stages':{'los_angeles':{}}},{'source_sha256':'bad'}):
            r=self.c.post('/api/stage-optimize',json={'project':p,'id':'los_angeles'});self.assertEqual(r.status_code,400)
