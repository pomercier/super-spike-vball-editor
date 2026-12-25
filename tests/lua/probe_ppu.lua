-- Raw register writes; retain CPU PC and the observed PPU destination where known.
local probe = {}
function probe.start(path)
    assert(type(memory.registerwrite) == "function","memory.registerwrite unavailable")
    local f=assert(io.open(path,"w"))
    f:write("frame,reg,value,pc,a,x,y,ppu_candidate\n")
    local latch=0
    local address=nil
    local increment=1
    local function reg(name)
        if type(memory.getregister)~="function" then return -1 end
        local ok,v=pcall(memory.getregister,name)
        return ok and type(v)=="number" and v or -1
    end
    local function onwrite(addr,size,value)
        if type(value)~="number" then return end
        local candidate=-1
        if addr==0x2000 then increment=bit.band(value,4)~=0 and 32 or 1
        elseif addr==0x2005 then latch=1-latch
        elseif addr==0x2006 then
            if latch==0 then address=bit.band(value,63)*256; latch=1
            else address=bit.band(address or 0,0x3F00)+value; latch=0 end
        elseif addr==0x2007 and address then
            candidate=address
            address=(address+increment)%0x4000
        end
        f:write(string.format("%d,%04X,%02X,%04X,%02X,%02X,%02X,%d\n",emu.framecount(),addr,value,reg("pc"),reg("a"),reg("x"),reg("y"),candidate))
    end
    for _,a in ipairs({0x2000,0x2001,0x2005,0x2006,0x2007,0x8000,0x8001,0xA000,0xC000,0xC001,0xE000,0xE001}) do
        memory.registerwrite(a,onwrite)
    end
    if type(memory.registerread)=="function" then
        memory.registerread(0x2002,function() latch=0 end)
    end
    function probe.close() f:flush(); f:close() end
end
return probe
