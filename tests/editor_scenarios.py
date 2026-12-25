"""End-to-end editor API projects, preserved as separate test artifacts."""
import sys, json, base64, copy, io, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'web_editor'))
from server import app, SHA, ORIGINAL, STAGES, GROUPS
from patch_gen import apply_ips
from PIL import Image, ImageDraw
OUT=ROOT/'build/editor_scenarios'
OUT.mkdir(exist_ok=True)
c=app.test_client()
results=[]
def data(im):
    b=io.BytesIO();im.save(b,format='PNG')
    return 'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()
def overlay(path):
    return {'image':data(Image.open(ROOT/path)), 'image_kind':'overlay','mode':'full_nametable'}
def test(name,cond,details=''):
    results.append({'test':name,'pass':bool(cond),'details':details})
    print('PASS' if cond else 'FAIL',name,details,flush=True)
def compile(name,p):
    r=c.post('/api/compile',json=p)
    if r.status_code!=200:
        test(name,False,r.json);return None
    j=r.json;rom=base64.b64decode(j['rom']);patch=base64.b64decode(j['patch'])
    folder=OUT/name;folder.mkdir(exist_ok=True)
    for f,v in [('project.json',p),('diff_report.json',j['report'])]:
        (folder/f).write_text(json.dumps(v,indent=2))
    (folder/'patched.nes').write_bytes(rom);(folder/'patch.ips').write_bytes(patch)
    test(name,apply_ips(ORIGINAL,patch)==rom and len(rom)==len(ORIGINAL),str(j['report']['total_bytes_changed'])+' octets')
    return folder/'patched.nes'
def main():
    base={'source_sha256':SHA}
    user=ROOT/'spike_project.json'; before=user.read_bytes()
    compile('projet_utilisateur',json.loads(before))
    test('projet utilisateur intact',user.read_bytes()==before)
    p=json.loads((ROOT/'build/phase3_combined/project.json').read_text())
    # Original abstract drawings from the prior phase; combine in a single web-editor project.
    p['screens'].update({k:overlay('build/phase3_all_groups/'+k+'.png') for k in GROUPS if k!='map'})
    p['stages'].update({'chicago':{'name':'GATINEAU'[:7],**overlay('build/phase2_demo/full_art_overlay.png')},'new_york':{'name':'MONTREAL'},'las_vegas':{'name':'SHERBROOKE'},'los_angeles':{'name':'TROIS RIV'} })
    # Original artwork and palette from distinct stage assets; conservative names.
    p['stages']['chicago']['name']='LEVIS'
    p['stages']['los_angeles']['name']='TROIS RIV'
    s=STAGES['los_angeles']; palette=list(s['palettes']['original_16_bytes_hex']);palette[2]='21' if palette[2]!='21' else '11'
    p['stages']['los_angeles']['palette']=palette
    p['stages']['los_angeles'].update({'image':data(Image.open(ROOT/'build/phase2_demo/los_angeles_custom.png')),'image_kind':'sheet','mode':'tile_sheet'})
    # Use the same proven mode spelling as prior fixtures.
    s0=json.loads((ROOT/'build/phase2_demo/stages_demo.json').read_text())
    p['stages']['los_angeles']['mode']=next(s['edit_mode'] for s in s0['stages'] if s['id']=='los_angeles')
    compile('festival_quebec',p)
    # Independent photo conversion test across reduction levels (original generated artwork).
    im=Image.new('RGB',(96,64),'#162c60');d=ImageDraw.Draw(im)
    d.ellipse((8,6,40,38),fill='#f6e5a1');d.polygon([(0,60),(45,24),(94,60)],fill='#52ac88')
    for detail in [1,2,4,8]:
        q={**base,'screens':{'map':{'image':data(im),'image_kind':'photo','mode':'full_nametable','region':[32,80,16,16],'detail':detail}}}
        compile('photo_'+str(detail),q)
    # All catalog resources and previews from the combined project.
    for kind,items,dim in [('stage',STAGES,(512,240)),('screen',GROUPS,(256,240))]:
        for id in items:
            for variant in ('ref','mask','template','sheet'):
                r=c.get(f'/api/resource/{kind}/{id}/{variant}');test(f'{kind}/{id}/{variant}',r.status_code==200)
                r.close()
            r=c.post('/api/preview',json={'project':base,'kind':kind,'id':id})
            test(f'preview {kind}/{id}',r.status_code==200 and Image.open(io.BytesIO(base64.b64decode(r.json['image'].split(',')[1]))).size==dim)
    bad=[('SHA',{'source_sha256':'bad'}),('nom long',{**base,'teams':{'playable_1':{'name':'A'*100}}}),('equipe inconnue',{**base,'teams':{'X':{}}}),('terrain inconnu',{**base,'stages':{'X':{}}}),('image invalide',{**base,'screens':{'map':{'image':'bad'}}}),('region non alignee',{**base,'screens':{'map':{'image':data(im),'region':[1,80,16,16]}}}),('detail invalide',{**base,'screens':{'map':{'image':data(im),'detail':3}}}),('CHR verrouille',{**base,'chr':{'0':'00'*16}}),('CHR hors limite',{**base,'expert':True,'chr':{'8192':'00'*16}})]
    for name,q in bad:
        r=c.post('/api/compile',json=q);test('rejet '+name,r.status_code==400,str(r.status_code))
    test('source intacte',hashlib.sha256((ROOT/'rom/original.nes').read_bytes()).hexdigest()==SHA)
    (OUT/'scenario_results.json').write_text(json.dumps(results,indent=2))
    print(f'{sum(r["pass"] for r in results)}/{len(results)}',flush=True)
if __name__=='__main__':main()
