"""Reuse Gate 1 fixtures; capture stage load pointers, active play and VS menu labels."""
import os
from run_all import run,ROOT
ORIGINAL=ROOT/"rom/original.nes"
AM="300,START,100,START,100,START,100,"
WO="300,START,100,START,100,DOWN,START,100,"
EX="300,START,100,START,100,UP,START,100,"
POST="START,120,intro,A,160,center,ASYM120,view1,ASYM120,view2,ASYM120,view3,ASYM120,view4"
VS="300,START,100,DOWN,DOWN,START,100,DOWN,DOWN,DOWN,START,100,"+("UP,40,"*6)+"s0,"+",".join(sum((["RIGHT","40",f"s{i}"] for i in range(1,7)),[]))
def run_stage(i,tag=None,rom=None):
    os.environ.pop("SPIKE_STAGE_INDEX",None)
    if i<12: os.environ["SPIKE_STAGE_INDEX"]=str(i)
    try: run(tag or f"p2_stage_{i}",(AM if i<5 else WO if i<12 else EX)+POST,rom or ORIGINAL,script="test_stages.lua")
    finally:os.environ.pop("SPIKE_STAGE_INDEX",None)
if __name__=="__main__":
    for i in range(13):run_stage(i)
    run("p2_vs_names",VS,ORIGINAL,script="test_stages.lua")
    prefix="300,START,100,DOWN,DOWN,START,100,DOWN,DOWN,DOWN,START,100,"+("UP,40,"*6)
    for i in range(6):
        seq=prefix+("RIGHT,40,"*i)+"config,START,120,START,180,match"
        run(f"p2_vs_match_{i}",seq,ORIGINAL,script="test_stages.lua")
