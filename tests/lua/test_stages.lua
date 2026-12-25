local root=assert(os.getenv("SPIKE_ROOT"), "SPIKE_ROOT missing")
local tag=os.getenv("SPIKE_TAG") or "phase0"
local out=root.."/build/screenshots/"..tag
local trace=root.."/workspace/traces/"..tag
local log=assert(io.open(trace.."_smoke.txt","w"))
local function note(s) log:write(s.."\n"); log:flush() end
for _,pair in ipairs({{"gui.savescreenshotas",gui.savescreenshotas},{"gui.savescreenshot",gui.savescreenshot},{"gui.gdscreenshot",gui.gdscreenshot},{"emu.exit",emu.exit},{"joypad.set",joypad.set},{"emu.frameadvance",emu.frameadvance},{"memory.registerwrite",memory.registerwrite},{"memory.registerread",memory.registerread},{"memory.getregister",memory.getregister},{"ppu.readbyte",ppu and ppu.readbyte},{"savestate.save",savestate.save}}) do
    note(pair[1].."="..type(pair[2]))
end
local probe=dofile(root.."/tests/lua/probe_ppu.lua")
probe.start(trace.."_ppu.csv")
local stream=assert(io.open(trace.."_streams.csv","w"))
stream:write("frame,ptr,dest,bank8,bankA,bankC,bankE\n")
local function fingerprint(addr)
    local t={}
    for j=0,31 do t[#t+1]=string.format("%02x",memory.readbyte(addr+j)) end
    return table.concat(t)
end
memory.registerexec(0x8419,function()
    if memory.readbyte(0x8419)==0x98 and memory.readbyte(0x841A)==0x48 and memory.readbyte(0x841B)==0xA5 and memory.readbyte(0x841C)==0xE2 then
        local ptr=memory.readbyte(0x2f)+256*memory.readbyte(0x30)
        local dst=256*memory.readbyte(0x1f)+memory.readbyte(0x20)
        stream:write(string.format("%d,%04x,%04x,%s,%s,%s,%s\n",emu.framecount(),ptr,dst,fingerprint(0x8000),fingerprint(0xa000),fingerprint(0xc000),fingerprint(0xe000)))
    end
end)

local stage=os.getenv("SPIKE_STAGE_INDEX")
if stage then
    stage=assert(tonumber(stage))
    assert(stage>=0 and stage<=11,"stage probe outside observed table range")
    local done=false
    memory.registerexec(0x97C4,function()
        if not done then
            -- 97C4 = LDY $54, then LDA $9901,Y / STA $80 (PRG 0x157C4).
            if memory.readbyte(0x97C4)==0xA4 and memory.readbyte(0x97C5)==0x54 and memory.readbyte(0x97C6)==0xB9 and memory.readbyte(0x97C7)==0x01 and memory.readbyte(0x97C8)==0x99 then
                note(string.format("stage probe PC=97C4 $54 old=%d injected=%d",memory.readbyte(0x54),stage))
                memory.writebyte(0x54,stage); done=true
            end
        end
    end)
end
emu.speedmode("maximum")
local function advance(n,pad)
    for i=1,n do joypad.set(1,pad or {}); joypad.set(2,{}); emu.frameadvance() end
end
local function capture(name,slot)
    local path=out.."/"..name
    -- Keep raw GD as a deterministic independent fallback.
    if type(gui.gdscreenshot)=="function" then
        local raw=assert(io.open(path..".gd","wb")); raw:write(gui.gdscreenshot()); raw:close()
    end
    if type(gui.savescreenshotas)=="function" then
        local ok,v=pcall(gui.savescreenshotas,path..".png"); note("screenshotas="..tostring(ok)..":"..tostring(v))
    elseif type(gui.savescreenshot)=="function" then
        local ok,v=pcall(gui.savescreenshot); note("screenshot="..tostring(ok)..":"..tostring(v))
    end
    -- Persistent final state is produced by FCEUX --savestate (not Lua temporary slots).
    if ppu and type(ppu.readbyte)=="function" then
        local f=assert(io.open(trace.."_"..name.."_vram.bin","wb"))
        for a=0,0x3fff do f:write(string.char(ppu.readbyte(a))) end
        f:close()
    end
    local r=assert(io.open(trace.."_"..name.."_ram.bin","wb"))
    for a=0,0x7ff do r:write(string.char(memory.readbyte(a))) end
    r:close()
    note(name.." frame="..emu.framecount())
end
-- Sequence controlled by explicit tokens: N frames idle; START/A/B/... tap; capture label.
local sequence=os.getenv("SPIKE_SEQUENCE") or "300,title,START,100,mode,START,100,course,START,100,menu,DOWN,START,120,team_select,START,100,menu_again,START,180,circuit_map,A,180,match"
local slot=1
for token in string.gmatch(sequence,"[^,]+") do
    local n=tonumber(token)
    if n then advance(n)
    elseif token=="SCOREPROBE" then
        assert(os.getenv("SPIKE_RESULT_TEST")=="1")
        -- Test-only BCD score state; actual scoring and result code is unmodified.
        -- PRG 1C2D1 compares B5 7B/C5 67; 1E878 updates 7B/7C in BCD.
        note(string.format("SCOREPROBE old=%02X/%02X threshold=%02X",memory.readbyte(0x7b),memory.readbyte(0x7c),memory.readbyte(0x67)))
        local target=tonumber(os.getenv("SPIKE_RESULT_TARGET") or "5",16)
        assert(memory.readbyte(0x67)==target,"unexpected score target for test fixture")
        local near=(target%16==0) and (target-7) or (target-1)
        if os.getenv("SPIKE_RESULT_SIDE")=="right" then
            memory.writebyte(0x7b,0); memory.writebyte(0x7c,near)
            local affiliate=tonumber(os.getenv("SPIKE_RESULT_AFFILIATE") or "")
            if affiliate then
                assert(affiliate>=0 and affiliate<=56,"affiliation fixture outside verified table")
                memory.writebyte(0x80,affiliate)
                note("SCOREPROBE opponent affiliation $80="..affiliate)
            end
            note(string.format("SCOREPROBE injected 00/%02X (RAM only)",near))
        else
            memory.writebyte(0x7b,near); memory.writebyte(0x7c,0)
            note(string.format("SCOREPROBE injected %02X/00 (RAM only)",near))
        end
    elseif string.match(token,"^ASYM%d+$") then
        for i=1,tonumber(string.sub(token,5)) do
            local tap=(i%20<4);local tapb=(i%20>=10 and i%20<=13)
            local left=(i%240<90);local right=(i%240>=120 and i%240<210)
            joypad.set(1,{A=tap,B=tapb,left=left,right=right}); joypad.set(2,{A=tap,B=tapb});emu.frameadvance()
        end
    elseif string.match(token,"^PLAY%d+$") then
        for i=1,tonumber(string.sub(token,5)) do
            local tap=(i%20==1); local tapb=(i%20==11)
            joypad.set(1,{A=tap,B=tapb}); joypad.set(2,{A=tap,B=tapb}); emu.frameadvance()
        end
    elseif token=="START" or token=="SELECT" or token=="A" or token=="B" or token=="UP" or token=="DOWN" or token=="LEFT" or token=="RIGHT" then
        local key=token:lower(); if token=="A" or token=="B" then key=token end
        advance(1,{[key]=true}); advance(1)
    else capture(token,slot<=9 and slot or nil); slot=slot+1 end
end
stream:close()
probe.close()
note("PASS_SCRIPT"); log:close()
if type(emu.exit)=="function" then emu.exit() end
