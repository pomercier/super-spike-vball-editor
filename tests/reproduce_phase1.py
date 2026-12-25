"""Reproduce all Gate 0/1 evidence from the source; preserve edited teams.json.
The stage/score fixtures are confined to emulator RAM and are explicitly enabled.
"""
import os,sys,subprocess,json
from pathlib import Path
from run_all import ROOT,run
def tool(*args):
    subprocess.run([sys.executable,*args],cwd=ROOT,check=True)
def fixture(**kw):
    keys=("SPIKE_STAGE_INDEX","SPIKE_RESULT_TEST","SPIKE_RESULT_SIDE","SPIKE_RESULT_TARGET","SPIKE_RESULT_AFFILIATE")
    for k in keys:os.environ.pop(k,None)
    os.environ.update({k:str(v) for k,v in kw.items()})
def main():
    fixture();tool("tools/phase0_audit.py");tool("tools/chr_export.py")
    run("phase0")
    root="300,START,100,START,100,START,100,"
    menu=root+"DOWN,START,120,"
    run("team_scan",menu+",".join(["t0"]+sum((["DOWN","100",f"t{i}"] for i in range(1,10)),[])))
    selection=root+"DOWN,DOWN,START,120,"
    run("affiliations_slow",selection+",".join(["s0"]+sum((["DOWN","60",f"s{i}"] for i in range(1,51)),[])))
    run("vs_state","300,START,100,DOWN,DOWN,START,100,DOWN,DOWN,START,120,states,DOWN,60,down,START,100,after")
    world="300,START,100,START,100,DOWN,START,100,"
    for i in range(12):
        fixture(SPIKE_STAGE_INDEX=i)
        run(f"opponent_{i}",(root if i<5 else world)+"START,120,intro,A,160,match")
    fixture()
    run("exercise","300,START,100,START,100,UP,START,100,menu,START,120,intro,A,160,match")
    # The score fixture accelerates the real result screen, using an actual 5-point VS match.
    end="300,START,100,DOWN,DOWN,START,100,DOWN,DOWN,DOWN,START,100,UP,40,UP,40,UP,40,UP,40,UP,40,LEFT,40,LEFT,40,config5,START,120,menu,START,200,match,SCOREPROBE,ASYM300,p300,ASYM300,p600,ASYM300,p900,ASYM300,p1200"
    fixture(SPIKE_RESULT_TEST=1)
    run("victory_probe",end)
    for stage,tag,seq in ((4,"american_final_probe",root),(11,"world_final_probe",world)):
        fixture(SPIKE_STAGE_INDEX=stage,SPIKE_RESULT_TEST=1,SPIKE_RESULT_TARGET=15)
        run(tag,seq+"START,120,intro,A,180,match,SCOREPROBE,ASYM600,p600,ASYM600,p1200,ASYM600,p1800,ASYM600,p2400,ASYM600,p3000,ASYM600,p3600")
    fixture()
    tool("tools/inventory_teams.py")
    demo=ROOT/"build/phase1_demo";demo.mkdir(exist_ok=True)
    j=json.loads((ROOT/"workspace/team_layout.json").read_text())
    for t in j["teams"]:
        if t["id"]=="playable_1":t["new_display_name"]="PIERRE / MARC"
        if t["id"]=="opponent_5":
            t["new_display_name"]="SPAIN";t["occurrences"][1]["new_text"]="ESP"
    for a in j["affiliations"]:
        if a["original_text"]=="CALIFORNIA":
            a["new_text"]="QUEBEC";a["new_abbreviation"]="QC"
    (demo/"teams_demo.json").write_text(json.dumps(j,indent=2,ensure_ascii=False))
    tool("tools/build.py","--teams",str(demo/"teams_demo.json"),"--out",str(demo))
    rom=demo/"patched.nes"
    a=menu+"team_select,START,100,START,120,circuit_map,A,180,match,ASYM300,active"
    b=world+"START,120,intro,A,160,match,ASYM300,active"
    for tag,seq in (("player",a),("opponent",b)):
        run("phase1_baseline_"+tag,seq)
        run("phase1_demo_"+tag,seq,rom,"test_teams.lua")
    run("phase1_demo_affiliation",selection+"selection",rom,"test_teams.lua")
    fixture(SPIKE_RESULT_TEST=1)
    run("phase1_demo_victory",end,rom,"test_teams.lua")
    fixture(SPIKE_RESULT_TEST=1,SPIKE_RESULT_SIDE="right",SPIKE_RESULT_AFFILIATE=55)
    award="300,START,100,DOWN,DOWN,START,100,DOWN,DOWN,DOWN,START,100,UP,40,UP,40,UP,40,UP,40,UP,40,LEFT,40,LEFT,40,START,120,START,200,SCOREPROBE,ASYM300,p300,"+",".join(sum((["20",f"p{i}"] for i in range(320,501,20)),[]))
    run("phase1_demo_opponent_award",award,rom,"test_teams.lua")
    fixture()
    tool("tests/test_phase1.py")
    tool("tools/build.py")
if __name__=="__main__":main()
