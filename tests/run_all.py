"""Run the FCEUX smoke/probe harness, with isolated config and hard timeout."""
import os, subprocess, shutil, sys
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
def run(tag="phase0", sequence=None, rom=None, script="test_smoke.lua"):
    directory=ROOT/"build/screenshots"/tag; directory.mkdir(parents=True,exist_ok=True)
    config=ROOT/"workspace/fceux_config"; config.mkdir(exist_ok=True)
    env=dict(os.environ,SPIKE_ROOT=str(ROOT),SPIKE_TAG=tag,QT_QPA_PLATFORM="xcb",SDL_AUDIODRIVER="dummy",SDL_VIDEODRIVER="dummy",XDG_CONFIG_HOME=str(config))
    if sequence: env["SPIKE_SEQUENCE"]=sequence
    path=Path(rom or ROOT/"build/patched.nes").resolve()
    if not path.is_file():raise FileNotFoundError(f"ROM de test absente : {path}")
    cmd=["fceux","--no-config","--config-dir",str(config),"--sound","0","--savestate","2","--loadlua",str(ROOT/"tests/lua"/script),str(path)]
    if os.environ.get("SPIKE_XVFB")=="1" and shutil.which("xvfb-run"): cmd=["xvfb-run","-a"]+cmd
    else: env["QT_QPA_PLATFORM"]="offscreen"
    logfile=ROOT/"workspace/traces"/f"{tag}_fceux.log"
    with logfile.open("w") as f:
        try: p=subprocess.run(cmd,cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=30)
        except subprocess.TimeoutExpired: raise RuntimeError(f"Timeout FCEUX; {logfile}")
    for raw in directory.glob("*.gd"):
        data=raw.read_bytes()
        if len(data)!=11+256*240*4: raise RuntimeError(f"GD inattendu: {raw} taille={len(data)}")
        im=Image.frombytes("RGB",(256,240),data[11:],"raw","XRGB")
        im.save(raw.with_suffix(".png"))
    trace=ROOT/"workspace/traces"/f"{tag}_smoke.txt"
    if p.returncode or not trace.exists() or "PASS_SCRIPT" not in trace.read_text(): raise RuntimeError(f"FCEUX {p.returncode}; lire {logfile} et {trace}")
    f=config/"fcs"/f"{path.stem}.fc2"
    if not f.is_file() or f.stat().st_size==0: raise RuntimeError("FCEUX did not produce a persistent .fc2 state")
    shutil.copy2(f,ROOT/"workspace/savestates"/f"{tag}_{f.name}")
    print(f"PASS script {tag}, {len(list(directory.glob('*.png')))} PNG")
if __name__=="__main__": run(*sys.argv[1:])
