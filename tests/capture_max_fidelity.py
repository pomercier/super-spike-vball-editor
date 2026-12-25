"""Real FCEUX gameplay and synchronized control captures for final export."""
import os,sys,subprocess
from pathlib import Path
import capture_editor_gameplay as e
from capture_phase2 import run_stage,AM
ROOT=e.ROOT
out=ROOT/'build/max_fidelity/release'
rom=out/'Garden_Max_Fidelity.nes'
assert rom.exists()
e.VID=out/'video';e.VID.mkdir(exist_ok=True)
for i,tag in [(4,'max_fidelity_la'),(0,'max_fidelity_control_0'),(5,'max_fidelity_control_5')]:run_stage(i,tag,rom)
prefix='300,START,100,DOWN,DOWN,START,100,DOWN,DOWN,DOWN,START,100,'+'UP,40,'*6
clips=[
 e.capture('vs','01 | Los Angeles - Versus','Deux manettes, selection normale, services et points',prefix+'RIGHT,40,'*4+'START,120,START,180,REC,PLAY2400,STOP',rom=rom),
 e.capture('circuit','02 | Los Angeles - Circuit','Selection acceleree en RAM de test, score et restauration reels',AM+'REC,START,120,A,160,PLAY1440,STOP',4,rom=rom)]
listfile=e.VID/'concat.txt';listfile.write_text(''.join(f'file {x.name}\n' for x in clips))
e.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',str(listfile),'-c','copy','-movflags','+faststart',str(out/'Garden_Max_Fidelity_Gameplay.mp4')])
