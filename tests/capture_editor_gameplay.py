"""Actual FCEUX frame captures at 30 fps and an annotated local MP4 montage."""
import os,subprocess,re,json,sys
from pathlib import Path
from capture_phase2 import AM,WO,EX
from run_all import ROOT
OUT=ROOT/'build/editor_scenarios'
VID=OUT/'video';VID.mkdir(exist_ok=True)
ROM=OUT/'festival_quebec/patched.nes'
CONFIG=ROOT/'workspace/fceux_config'
FONT='/usr/share/fonts/TTF/DejaVuSans-Bold.ttf'
def run(cmd,**kw):subprocess.run(cmd,check=True,**kw)
def capture(tag,title,subtitle,seq,stage=None,rom=ROM):
    raw=VID/(tag+'.xrgb'); log=VID/(tag+'.txt');clip=VID/(tag+'.mp4')
    env=dict(os.environ,SPIKE_VIDEO_RAW=str(raw),SPIKE_VIDEO_LOG=str(log),SPIKE_SEQUENCE=seq,QT_QPA_PLATFORM='offscreen',SDL_AUDIODRIVER='dummy',SDL_VIDEODRIVER='dummy',XDG_CONFIG_HOME=str(CONFIG))
    env.pop('SPIKE_STAGE_INDEX',None)
    if stage is not None:env['SPIKE_STAGE_INDEX']=str(stage)
    with (VID/(tag+'.log')).open('w') as f:
        run(['fceux','--no-config','--config-dir',str(CONFIG),'--sound','0','--loadlua',str(ROOT/'tests/lua/capture_gameplay.lua'),str(rom)],env=env,stdout=f,stderr=subprocess.STDOUT,timeout=90)
    assert 'PASS' in log.read_text(),log.read_text()
    count=int(re.search(r'frames=(\d+)',log.read_text())[1]);assert raw.stat().st_size==count*256*240*4
    filter=f"scale=768:720:flags=neighbor,pad=768:800:0:56:0x101522,drawtext=fontfile={FONT}:text='{title}':fontsize=22:fontcolor=white:x=15:y=8,drawtext=fontfile={FONT}:text='{subtitle}':fontsize=14:fontcolor=0x91c9fa:x=15:y=34,drawtext=fontfile={FONT}:text='SPIKE STUDIO  |  FCEUX  |  NTSC':fontsize=13:fontcolor=white:x=15:y=780"
    run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-pixel_format','0rgb','-video_size','256x240','-framerate','30','-i',str(raw),'-vf',filter,'-c:v','libx264','-preset','veryfast','-crf','19','-pix_fmt','yuv420p','-threads','2',str(clip)])
    raw.unlink();print(tag,log.read_text().splitlines()[0],flush=True);return clip
def main():
    clips=[]
    # Menu navigation before the first match: normal button inputs.
    clips.append(capture('00_menu','01 | Navigation et equipes','Navigation reelle - projet Festival Quebec','300,REC,START,100,START,100,START,100,DOWN,START,90,DOWN,90,DOWN,90,DOWN,90,STOP'))
    # All match configurations, not merely screenshots; later opponents reached via known RAM fixture.
    names=['QUEBEC / Daytona','MONTREAL / New York','LEVIS / Chicago','SHERBROOKE / Las Vegas','TROIS RIV / Los Angeles','Hawaii - adversaire 1','Hawaii - adversaire 2','Hawaii - adversaire 3','Hawaii - adversaire 4','Hawaii - adversaire 5','US Navy','URSS','Entrainement']
    for i,name in enumerate(names):
        seq=(AM if i<5 else WO if i<12 else EX)+'REC,START,120,A,160,PLAY420,STOP'
        subtitle='Match reel - selection acceleree via RAM test' if i<12 else 'Mode Exercise - navigation normale'
        clips.append(capture(f'{i+1:02d}_match',f'{i+2:02d} | {name}',subtitle,seq,i if i<12 else None))
    # Actual VS configuration, stage selected by controller.
    prefix='300,START,100,DOWN,DOWN,START,100,DOWN,DOWN,DOWN,START,100,'+'UP,40,'*6
    clips.append(capture('14_vs','15 | Versus - deux manettes','Configuration, service et echanges - sans fixture',prefix+'REC,RIGHT,40,RIGHT,40,START,120,START,180,PLAY480,STOP'))
    clips.append(capture('15_user','16 | Projet utilisateur','Douze affiliations QUEBEC - projet sauvegarde intact',AM+'DOWN,DOWN,START,120,REC,DOWN,60,DOWN,60,DOWN,60,DOWN,60,DOWN,60,START,100,START,120,A,160,PLAY300,STOP',rom=OUT/'projet_utilisateur/patched.nes'))
    # Longer uncut rallies to reveal camera movement, real points and transitions.
    clips.append(capture('16_long','17 | Circuit americain - match prolonge','Echanges et points reels - sans fixture',AM+'START,120,A,160,REC,PLAY1680,STOP'))
    clips.append(capture('17_long','18 | World Cup - match prolonge','Echanges et points reels - adversaire de depart',WO+'START,120,A,160,REC,PLAY1680,STOP'))
    clips.append(capture('18_long','19 | Versus - match prolonge','Deux manettes - sans fixture',prefix+'RIGHT,40,RIGHT,40,RIGHT,40,START,120,START,180,REC,PLAY1680,STOP'))
    listing=VID/'concat.txt';listing.write_text(''.join(f"file {p.name}\n" for p in clips))
    dest=OUT/'Super_Spike_Editor_Gameplay.mp4'
    run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',str(listing),'-c','copy','-movflags','+faststart',str(dest)])
    print(dest,flush=True)
if __name__=='__main__':main()
