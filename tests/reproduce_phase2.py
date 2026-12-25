"""Replay Gate 2 against the pristine source and existing original-art demo fixtures.
The editable data/stages.json and data/teams.json are preserved.
"""
from pathlib import Path
import subprocess,sys
from run_all import ROOT,run
from capture_phase2 import run_stage,VS

def call(*args):
    subprocess.run([sys.executable,*args],cwd=ROOT,check=True)
def main():
    call("tests/capture_phase2.py")
    call("tools/inventory_stages.py")
    demos={
        "phase2_demo":"phase2_demo/stages_demo.json",
        "phase2_font_demo":"phase2_demo/stages_extra_font.json",
        "phase2_full_demo":"phase2_demo/stages_full.json",
        "phase2_full_art_demo":"phase2_demo/stages_full_art.json",
        "phase2_all_groups":"phase2_all_groups/stages_test.json",
    }
    for out,config in demos.items():
        call("tools/build.py","--teams","workspace/team_layout.json","--stages","build/"+config,"--out","build/"+out)
    run_stage(4,"p2_demo_la",ROOT/"build/phase2_demo/patched.nes")
    run_stage(5,"p2_demo_hawaii",ROOT/"build/phase2_demo/patched.nes")
    run("p2_demo_vs",VS,ROOT/"build/phase2_demo/patched.nes","test_stages.lua")
    run_stage(0,"p2_demo_extra_font",ROOT/"build/phase2_font_demo/patched.nes")
    run("p2_demo_extra_vs",VS,ROOT/"build/phase2_font_demo/patched.nes","test_stages.lua")
    run_stage(0,"p2_demo_full",ROOT/"build/phase2_full_demo/patched.nes")
    run_stage(2,"p2_demo_full_art",ROOT/"build/phase2_full_art_demo/patched.nes")
    for i in [0,1,2,3,4,5,10,11,12]:run_stage(i,f"p2_all_{i}",ROOT/"build/phase2_all_groups/patched.nes")
    call("tests/test_phase2.py")
    call("tests/test_phase1.py")
if __name__=="__main__":main()
