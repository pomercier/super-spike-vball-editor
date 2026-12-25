from capture_editor_gameplay import *
import capture_editor_gameplay as engine
OUT=ROOT/'build/extreme_editor';VID=OUT/'video';VID.mkdir(exist_ok=True)
engine.VID=VID
ROM=OUT/'Spike_Orbital_Extreme.nes'
def scene(tag,title,subtitle,seq,stage=None):
    return engine.capture(tag,title,subtitle,seq,stage,rom=ROM)
def main():
    clips=[scene('00_menu','ORBITAL VOLLEY | Equipes','Art original - portraits et menu','300,REC,START,100,START,100,START,100,DOWN,START,90,DOWN,90,DOWN,90,DOWN,90,STOP')]
    stages=[(0,'ORBIT'),(1,'NEBULA'),(2,'NEXUS'),(3,'STAR CITY'),(4,'CYBER DOME'),(5,'LUNA'),(10,'STATION NAVALE'),(11,'BASE ORBITALE'),(12,'ENTRAINEMENT')]
    for index,(i,name) in enumerate(stages):
        seq=(AM if i<5 else WO if i<12 else EX)+'REC,START,120,A,160,PLAY720,STOP'
        clips.append(scene(f'{index+1:02d}_match',f'{name} | Terrain {index+1}', 'FCEUX - selection acceleree RAM' if i<12 else 'FCEUX - mode Exercise',seq,i if i<12 else None))
    prefix='300,START,100,DOWN,DOWN,START,100,DOWN,DOWN,DOWN,START,100,'+'UP,40,'*6
    clips.append(scene('10_vs','VERSUS | Match prolonge','Deux manettes - score naturel',prefix+'RIGHT,40,RIGHT,40,RIGHT,40,START,120,START,180,REC,PLAY1680,STOP'))
    listing=VID/'concat.txt';listing.write_text(''.join(f'file {p.name}\n' for p in clips))
    dest=OUT/'Spike_Orbital_Extreme_Gameplay.mp4'
    run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',str(listing),'-c','copy','-movflags','+faststart',str(dest)])
    print(dest,flush=True)
if __name__=='__main__':main()
