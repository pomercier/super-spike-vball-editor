-- Real FCEUX frames; stage selection fixture is RAM-only, same proven hook as Gate 2.
local f=assert(io.open(assert(os.getenv("SPIKE_VIDEO_RAW")),"wb"))
local log=assert(io.open(assert(os.getenv("SPIKE_VIDEO_LOG")),"w"))
local stage=tonumber(os.getenv("SPIKE_STAGE_INDEX") or "")
local selected=false
if stage then
 memory.registerexec(0x97C4,function()
  if not selected and memory.readbyte(0x97C4)==0xA4 and memory.readbyte(0x97C5)==0x54 and memory.readbyte(0x97C6)==0xB9 and memory.readbyte(0x97C7)==0x01 and memory.readbyte(0x97C8)==0x99 then
   memory.writebyte(0x54,stage); selected=true
  end
 end)
end
emu.speedmode("maximum")
local recording=false
local frames=0
local ticks=0
local function step(p1,p2)
 joypad.set(1,p1 or {});joypad.set(2,p2 or {});emu.frameadvance()
 if recording then
  ticks=ticks+1
  if ticks%2==0 then
   local s=gui.gdscreenshot(); assert(#s==245771,"Unexpected GD size")
   f:write(string.sub(s,12));frames=frames+1
  end
 end
end
for token in string.gmatch(assert(os.getenv("SPIKE_SEQUENCE")),"[^,]+") do
 local n=tonumber(token)
 if token=="REC" then recording=true; ticks=0
 elseif token=="STOP" then recording=false
 elseif n then for i=1,n do step() end
 elseif string.match(token,"^PLAY%d+$") then
  for i=1,tonumber(string.sub(token,5)) do
   local phase=(i+17*(stage or 0))%240
   step({A=i%20<4,B=i%20>=10 and i%20<14,left=phase<85,right=phase>=120 and phase<205},
        {A=i%27<4,B=i%27>=13 and i%27<17,left=phase>=120 and phase<180,right=phase<60})
  end
 else
  local k=token:lower(); if token=="A" or token=="B" then k=token end
  step({[k]=true});step()
 end
end
f:close()
log:write("frames="..frames.." stage_fixture="..tostring(selected).." score="..memory.readbyte(0x7b).."/"..memory.readbyte(0x7c).."\n")
assert(not stage or selected,"Stage fixture not triggered")
log:write("PASS\n");log:close();emu.exit()
