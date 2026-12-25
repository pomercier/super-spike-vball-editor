"""Synchronized raw frame check of live play, not lossy video pixels."""
from pathlib import Path
import subprocess, tempfile, os,json,sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
out=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/'build/max_fidelity/release'
prefix='300,START,100,DOWN,DOWN,START,100,DOWN,DOWN,DOWN,START,100,'+'UP,40,'*6
seq=prefix+'RIGHT,40,'*4+'START,120,START,180,REC,PLAY2400,STOP'
with tempfile.TemporaryDirectory(dir=out) as tmp:
 d=Path(tmp)
 logs=[]
 for i,rom in enumerate([ROOT/'rom/original.nes',out/'Garden_Max_Fidelity.nes']):
  f=d/f'{i}.xrgb';log=d/f'{i}.txt'
  env=dict(os.environ,SPIKE_VIDEO_RAW=str(f),SPIKE_VIDEO_LOG=str(log),SPIKE_SEQUENCE=seq,QT_QPA_PLATFORM='offscreen',SDL_AUDIODRIVER='dummy',SDL_VIDEODRIVER='dummy',XDG_CONFIG_HOME=str(ROOT/'workspace/fceux_config'))
  env.pop('SPIKE_STAGE_INDEX',None)
  r=subprocess.run(['fceux','--no-config','--config-dir',str(ROOT/'workspace/fceux_config'),'--sound','0','--loadlua',str(ROOT/'tests/lua/capture_gameplay.lua'),str(rom)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=90)
  assert r.returncode==0 and 'PASS' in log.read_text(),str(r)
  logs.append(log.read_text().splitlines()[0])
  assert f.stat().st_size==1200*240*256*4
 a,b=[np.memmap(d/f'{i}.xrgb',dtype=np.uint8,mode='r',shape=(1200,240,256,4)) for i in range(2)]
 n0=n1=bad=bottom_diff=0
 for i in range(0,1200,20):
  A=a[i:i+20,:,:,1:];B=b[i:i+20,:,:,1:]
  # Point-panel presence: high black coverage in its central interior, away
  # from the scoreboard and background. Same decision for both runs.
  p=(A[:,96:160,95:161].max(3)<16).mean((1,2))>.55
  q=(B[:,96:160,95:161].max(3)<16).mean((1,2))>.55
  n0+=int(p.sum());n1+=int(q.sum());bad+=int((p!=q).sum())
  bottom_diff+=int(np.any(A[:,176:]!=B[:,176:],axis=3).sum())
 assert logs[0]==logs[1],logs
 assert bad==0,(n0,n1,bad)
 assert bottom_diff==0,bottom_diff
 result={'raw_frames_per_rom':1200,'score_and_fixture_equal':logs[0],'overlay_presence_original':n0,'overlay_presence_modified':n1,'overlay_presence_mismatches':bad,'court_bottom_different_pixels':bottom_diff}
 (out/'motion_validation.json').write_text(json.dumps(result,indent=2));print(result)
