local f=assert(io.open(os.getenv("SPIKE_ROOT").."/workspace/traces/lua_api.txt","w"))
for _,n in ipairs({"emu","savestate","memory","ppu","gui","joypad","FCEU"}) do
 f:write("["..n.."]\n"); local t=_G[n]; if type(t)=="table" then for k,v in pairs(t) do f:write(tostring(k).." "..type(v).."\n") end end
end
f:close()
for i=1,300 do emu.frameadvance() end
emu.exit()
