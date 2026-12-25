"""Collect verified post-load nametable destinations from the existing traces."""
import csv,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
layout=json.loads((ROOT/'workspace/stage_layout.json').read_text())
data={'source_sha256':layout['source_sha256'],'stages':{}}
for s in layout['stages']:
    observed=set()
    for i in s['stage_indices']:
        tag=f'p2_stage_{i}';trace=ROOT/'workspace/traces'
        start=int(re.search(r'center frame=(\d+)',(trace/(tag+'_smoke.txt')).read_text())[1])
        with (trace/(tag+'_ppu.csv')).open() as f:
            for r in csv.DictReader(f):
                if int(r['frame'])<start or r['reg']!='2007':continue
                a=int(r['ppu_candidate'])-0x2000
                if 0<=a<2048 and a%1024<960:
                    observed.add(((a//1024)*32+a%32,(a%1024)//32))
    data['stages'][s['id']]=[list(x) for x in sorted(observed)]
(ROOT/'workspace/panorama_runtime.json').write_text(json.dumps(data,indent=2))
