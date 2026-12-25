local out=assert(os.getenv("SPIKE_WEB_CAPTURE"))
local stage=assert(tonumber(os.getenv("SPIKE_WEB_STAGE")))
assert(stage>=0 and stage<=12)
local selected=stage==12
if stage<12 then
 memory.registerexec(0x97C4,function()
  if not selected and memory.readbyte(0x97C4)==0xA4 and memory.readbyte(0x97C5)==0x54 and memory.readbyte(0x97C6)==0xB9 and memory.readbyte(0x97C7)==0x01 and memory.readbyte(0x97C8)==0x99 then
   memory.writebyte(0x54,stage);selected=true
  end
 end)
end
local audit=assert(io.open(out.."/restore_audit.txt","w"))
memory.registerexec(0x96F9,function()
 if memory.readbyte(0x96F9)==0x8D and memory.readbyte(0x96FA)==0x07 and memory.readbyte(0x96FB)==0x20 then
  local ptr=memory.readbyte(0xEA)+256*memory.readbyte(0xEB)
  local y=memory.getregister("y")
  audit:write(string.format("%d %04x %02x %02x %02x\n",emu.framecount(),ptr,y,memory.readbyte((ptr+y)%65536),memory.readbyte(0x0525)))
 end
end)
for _,pc in ipairs({0x974C,0x9752,0x9758}) do
 memory.registerexec(pc,function()
  if memory.readbyte(pc)==0x8D and memory.readbyte(pc+1)==0x07 and memory.readbyte(pc+2)==0x20 then
   local ptr=memory.readbyte(0xEE)+256*memory.readbyte(0xEF)
   local y=memory.getregister("y")
   audit:write(string.format("ATTR %d %04x %02x %02x\n",emu.framecount(),ptr,y,memory.readbyte((ptr+y)%65536)))
  end
 end)
end
emu.speedmode("maximum")
local function advance(n,p)
 for i=1,n do joypad.set(1,p or {});joypad.set(2,{});emu.frameadvance() end
end
local function tap(k) advance(1,{[k]=true});advance(1) end
advance(300);tap("start");advance(100);tap("start");advance(100)
if stage==12 then tap("up") elseif stage>=5 then tap("down") end
tap("start");advance(100);tap("start");advance(120);tap("A");advance(160)
assert(selected,"Terrain non atteint")
local function snap(name)
 local f=assert(io.open(out.."/"..name..".gd","wb"))
 f:write(gui.gdscreenshot());f:close()
end
snap("initial")
for i=1,1200 do
 local a=i%20<4;local b=i%20>=10 and i%20<14
 joypad.set(1,{A=a,B=b,left=i%240<90,right=i%240>=120 and i%240<210})
 joypad.set(2,{A=a,B=b});emu.frameadvance()
 if i==360 then snap("gameplay") elseif i==1200 then snap("late") end
end
local f=assert(io.open(out.."/status.txt","w"))
f:write(string.format("PASS %02x %02x\n",memory.readbyte(0x7b),memory.readbyte(0x7c)));f:close();audit:close();emu.exit()
