"""Test-only transport: real Flask routes without binding a socket."""
import sys,json,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'web_editor'))
from server import app
def handle(q):
 r=app.test_client().open(q['path'],method=q.get('method','GET'),json=q.get('body'))
 return {'status':r.status_code,'data':r.get_json() if r.is_json else None}
if len(sys.argv)>1:
 d=Path(sys.argv[1]);d.mkdir(exist_ok=True)
 for _ in range(18000):
  rq=d/'request.json';rs=d/'response.json'
  if (d/'stop').exists():break
  if rq.exists() and not rs.exists():
   try:
    q=json.loads(rq.read_text());rq.unlink();r=handle(q)
   except Exception as e:r={'status':500,'data':{'error':str(e)}}
   (d/'response.tmp').write_text(json.dumps(r));(d/'response.tmp').rename(rs)
  time.sleep(.01)
else:print(json.dumps(handle(json.load(sys.stdin))))
