"use strict";
const $=s=>document.querySelector(s), main=$("#main");
const DATA=window.SPIKE_DATA;
const STAGE=DATA.stage, TEAM=DATA.team, MAP=DATA.map;
const STAGES=Object.fromEntries(STAGE.stages.map(s=>[s.id,s]));
const GROUPS=Object.fromEntries(MAP.groups.map(g=>[g.id,g]));
const NESPAL=(()=>{const a=[];for(let i=0;i<192;i+=3)a.push([DATA.palette[i],DATA.palette[i+1],DATA.palette[i+2]]);return a;})();
let rom=null, romName="original.nes", page="home", project=fresh();

function fresh(){return {source_sha256:STAGE.source_sha256, teams:{}, affiliations:{}, stages:{}, screens:{}, chr:{}, prg:{}, expert:false};}
function clone(x){return JSON.parse(JSON.stringify(x));}
function E(tag,cls,text){const n=document.createElement(tag); if(cls) n.className=cls; if(text!==undefined) n.textContent=text; return n;}
function add(p,...nodes){for(const n of nodes) if(n) p.append(n); return p;}
function btn(text,fn,cls=""){const b=E("button",cls,text); b.type="button"; b.onclick=fn; return b;}
function panel(title,...content){return add(E("section","panel"),E("h2","",title),...content);}
function title(a,b){return add(E("div"),E("div","eyebrow","SPIKE STUDIO WEB / NES 2C02"),E("h1","",a),E("p","",b));}
function status(s,kind=""){const n=$("#footStatus"); n.textContent=s; n.className=kind;}
function download(name,blob){const a=E("a"); a.href=URL.createObjectURL(blob); a.download=name; a.style.display="none"; document.body.append(a); a.click(); setTimeout(()=>{a.remove(); URL.revokeObjectURL(a.href);},10000);}
function bytesFromHex(hex){const out=new Uint8Array(hex.length/2); for(let i=0;i<out.length;i++) out[i]=parseInt(hex.substr(i*2,2),16); return out;}
function hexFromBytes(b){return [...b].map(x=>x.toString(16).padStart(2,"0")).join("");}
function shaNote(){return rom?`ROM loaded: ${romName} (${rom.length} bytes)`:"No ROM loaded — click \"Load a ROM (.nes)\"";}

function switchPage(p){page=p; for(const n of document.querySelectorAll("nav button")) n.classList.toggle("active", n.dataset.page===p); render();}
for(const n of document.querySelectorAll("nav button")) n.onclick=()=>switchPage(n.dataset.page);

function decodeTile(bytes){ // 16 bytes -> 64 pixels (0-3)
  const out=[]; for(let y=0;y<8;y++){const lo=bytes[y], hi=bytes[y+8]; for(let x=0;x<8;x++){const bit=7-x; out.push(((lo>>bit)&1) | (((hi>>bit)&1)<<1));}} return out;
}
function encodeTile(pix){ // 64 values -> 16 bytes
  const out=new Uint8Array(16); for(let y=0;y<8;y++){let lo=0,hi=0; for(let x=0;x<8;x++){const p=pix[y*8+x]&3; const bit=7-x; if(p&1) lo|=1<<bit; if(p&2) hi|=1<<bit;} out[y]=lo; out[y+8]=hi;} return out;
}
function makeImageData(w,h){return new ImageData(w,h);}

function tileAddr(x,y){return (Math.floor(x/32))*1024 + y*32 + (x%32);}
function attrAddr(x,y){return (Math.floor(x/32))*1024 + 960 + Math.floor(y/4)*8 + Math.floor((x%32)/4);}
function attrShift(x,y){return (Math.floor((y%4)/2))*4 + (Math.floor((x%4)/2))*2;}
function palIndex(nt,x,y){return (nt[attrAddr(x,y)] >> attrShift(x,y)) & 3;}

function isMMC3Split(romBytes, stageId){
  const m = (window.SPIKE_DATA.mmc3||{})[stageId];
  if(!m || romBytes.length < 16+0x20000+262144) return false;
  if(romBytes[5] !== 0x20) return false;
  // IRQ vector points to $FF84
  if(romBytes[16+0x1FF81]!==0x4C || romBytes[16+0x1FF82]!==0x84 || romBytes[16+0x1FF83]!==0xFF) return false;
  const chrBase = romBytes[16 + 0x16100 + m.stage_idx];
  return chrBase >= 128;
}

function renderStageFromRom(s, romBytes){
  const m = (window.SPIKE_DATA.mmc3||{})[s.id];
  if(m && isMMC3Split(romBytes, s.id)){
    return renderMMC3Stage(s, romBytes, m);
  }
  const nt=new Uint8Array(2048);
  // Read descriptor from ROM (real state)
  const descOff = (m ? m.desc : (s.stage_descriptor_prg_offset || 0));
  if(descOff){
    let pos = descOff + 5;
    while(romBytes[16+pos] !== 0xFF){
      const ppu = romBytes[16+pos] | (romBytes[16+pos+1]<<8);
      const cpu = romBytes[16+pos+2] | (romBytes[16+pos+3]<<8);
      const plain = decodeRLE(romBytes, cpu, [2,3,14,15], ppu);
      const dst = ppu - 0x2000;
      nt.set(plain.slice(0, Math.max(0, 0x800 - dst)), dst);
      pos += 4;
      if(pos > descOff + 200) break;
    }
  } else {
    // fallback to layout pointers
    let root=true;
    for(const c of s.nametable.streams){
      if(root){
        const dst=parseInt(c.ppu_offset_hex,16);
        const cpu=parseInt(c.cpu_pointer_hex,16);
        const plain=decodeRLE(romBytes, cpu, [2,3,14,15], dst);
        nt.set(plain.slice(0, Math.max(0,0x800 - (dst-0x2000))), dst-0x2000);
      }
      root = (bytesFromHex(c.chain_hex)[2]===0);
    }
  }
  const banks=s.chr_banks.background_1k_banks.slice();
  // LA special case
  if(s.id==='los_angeles'){
    const tableOff = 16 + 0x1D000 + (0xD2D1 - 0xC000);
    const v=[romBytes[tableOff], romBytes[tableOff+1]];
    if(v[0]===100 && v[1]===101){ banks[2]=v[0]; banks[3]=v[1]; }
  }
  const chrOff=16+131072;
  const tiles=new Uint8Array(4096);
  for(let i=0;i<4;i++){ const b=banks[i]; const start=chrOff+b*1024; if(start+1024<=romBytes.length) tiles.set(romBytes.slice(start,start+1024), i*1024); }
  const palOff=16+parseInt(s.palettes.prg_offset_hex,16);
  const pal=romBytes.slice(palOff,palOff+16);
  return renderNametable(nt, tiles, pal);
}

function renderMMC3Stage(s, romBytes, m){
  const nt=new Uint8Array(2048);
  const prg = romBytes.slice(16, 16+131072);
  const descOff = m.desc;
  const stIdx = s.stage_indices[0];
  const rleBank = prg[0x1C000 + (0xD2C0 - 0xC000) + stIdx] || 3;
  const chrBase = prg[0x16100 + stIdx];
  const chrOff = 16+131072;
  // read descriptor
  let pos = descOff + 5;
  while(prg[pos] !== 0xFF){
    const ppu = prg[pos] | (prg[pos+1]<<8);
    const cpu = prg[pos+2] | (prg[pos+3]<<8);
    const banks = (cpu >= 0xA000) ? [2, rleBank, 14, 15] : [2, 3, 14, 15];
    const plain = decodeRLE(romBytes, cpu, banks, ppu);
    const dst = ppu - 0x2000;
    nt.set(plain.slice(0, Math.max(0, 0x800 - dst)), dst);
    pos += 4;
    if(pos > descOff + 200) break;
  }
  // palette
  const palOff = 16 + parseInt(s.palettes.prg_offset_hex,16);
  const pal = romBytes.slice(palOff, palOff+16);
  // R2-R5 original banks from descriptor
  const b0 = prg[descOff], b1 = prg[descOff+1], b2 = prg[descOff+2], b3 = prg[descOff+3];
  // 4-band render
  const bands = [
    [0,48,   [b0,b1,b2,b3]],
    [48,72,  [chrBase+4, chrBase+5, b2, b3]],
    [72,96,  [chrBase+2, chrBase+3, b2, b3]],
    [96,240, [chrBase+0, chrBase+1, b2, b3]],
  ];
  const img=makeImageData(512,240);
  for(const [y0,y1,bquad] of bands){
    const tiles=new Uint8Array(4096);
    for(let i=0;i<4;i++){ const b=bquad[i]; const start=chrOff+b*1024; if(start+1024<=romBytes.length) tiles.set(romBytes.slice(start,start+1024), i*1024); }
    const bandImg = renderNametable(nt, tiles, pal);
    // copy rows y0..y1
    for(let y=y0;y<y1;y++){
      const rowStart = y*512*4;
      const rowEnd = rowStart + 512*4;
      img.data.set(bandImg.data.slice(rowStart,rowEnd), rowStart);
    }
  }
  return img;
}

function renderNametable(nt, tiles, pal){
  const img=makeImageData(512,240);
  for(let y=0;y<30;y++) for(let x=0;x<64;x++){
    const t=nt[tileAddr(x,y)];
    const q=palIndex(nt,x,y);
    const pix=decodeTile(tiles.slice(t*16,t*16+16));
    for(let py=0;py<8;py++) for(let px=0;px<8;px++){
      const c=NESPAL[pal[q*4+pix[py*8+px]]&63]||[0,0,0];
      const i=((y*8+py)*512 + (x*8+px))*4;
      img.data[i]=c[0]; img.data[i+1]=c[1]; img.data[i+2]=c[2]; img.data[i+3]=255;
    }
  }
  return img;
}

function prgOffset(cpu){ // assumes banks [2,3,14,15] default for RLE decode like stage loader context
  // This is simplified; actual decode uses bank mapping passed in.
  if(cpu<0x8000||cpu>0xFFFF) throw new Error('CPU hors PRG');
  const bankIndex=Math.floor((cpu-0x8000)/8192);
  return {bankIndex, off:cpu&0x1FFF};
}
function decodeRLE(romBytes, ptr, banks, dest=0){
  // banks: list of PRG bank numbers for $8000,$A000,$C000,$E000 windows
  function getByte(cpu){
    if(cpu<0x8000||cpu>0xFFFF) throw new Error('ptr hors PRG');
    const window=Math.floor((cpu-0x8000)/8192);
    const b=banks[window];
    const off=16 + b*8192 + (cpu&0x1FFF);
    return romBytes[off];
  }
  const out=[];
  let guard=0;
  while(true){
    if(++guard>20000) throw new Error('RLE loop');
    let base=ptr; let y=0;
    function next(){ if(y>=256) throw new Error('RLE Y overflow'); const v=getByte(base+y); y++; return v; }
    while(true){
      const op=next();
      if(op===0){
        const lo=next(), hi=next();
        if(hi===0) return new Uint8Array(out);
        ptr = lo + 256*hi; break;
      }
      const n=op&63; const kind=op>>6;
      if(kind===0){ const b=next(); for(let i=0;i<n;i++) out.push(b); }
      else if(kind===1){ for(let i=0;i<n;i++) out.push(next()); }
      else if(kind===2){ const r=next(), b=next(); for(let k=0;k<r;k++) for(let i=0;i<n;i++) out.push(b); }
      else { const r=next(); const block=[]; for(let i=0;i<n;i++) block.push(next()); for(let k=0;k<r;k++) for(let i=0;i<n;i++) out.push(block[i]); }
      if(out.length>16384) throw new Error('RLE runaway');
    }
  }
}

function renderStage(s){
  if(!rom){ main.append(E('p','warn','Load a .nes ROM first.')); return; }
  let im;
  try{ im = renderStageFromRom(s, rom); }
  catch(e){
    // fallback to stored decoded data
    const nt=bytesFromHex(s.nametable.decoded_hex);
    const chrOff=16+131072; const banks=s.chr_banks.background_1k_banks;
    const tiles=new Uint8Array(4096); for(let i=0;i<4;i++) tiles.set(rom.slice(chrOff+banks[i]*1024, chrOff+banks[i]*1024+1024), i*1024);
    const palOff=16+parseInt(s.palettes.prg_offset_hex,16); const pal=rom.slice(palOff,palOff+16);
    im=renderNametable(nt,tiles,pal);
  }
  const c=E('canvas'); c.width=512; c.height=240; c.style.width='100%'; c.style.imageRendering='pixelated'; c.style.border='1px solid #456070'; c.style.borderRadius='8px';
  c.getContext('2d').putImageData(im,0,0);
  return c;
}

function readStageNameFromRom(romBytes, s){
  if(!romBytes || !s.name.editable) return s.name.original;
  try{
    for(const o of (s.name.occurrences||[])){
      if(o.context==='map_label') continue;
      if(o.prg_offset_hex && o.max_bytes){
        const off=16+parseInt(o.prg_offset_hex,16); const n=o.max_bytes;
        let name=''; let ok=true;
        for(let i=0;i<n;i++){ const b=romBytes[off+i]; if(b===63) name+=' '; else if(b<=25) name+=String.fromCharCode(65+b); else { ok=false; break; } }
        if(ok && name.trim()) return name.trimEnd();
      }
    }
  }catch(e){}
  return s.name.original;
}

function home(){
  main.append(title('Super Spike V\'Ball (NES) Editor','Web version: load your ROM, edit, download the modified ROM. Everything runs in your browser.'));
  main.append(panel('STEP 1 — Load your ROM', add(E('div','bighelp','1. Click "Load a ROM (.nes)". 2. Choose a stage. 3. Edit palette/name/tiles. 4. Click "Download modified ROM".'),
    add(E('div','toolbar'), btn('📥 Load a ROM (.nes)', ()=>$('#romFile').click(), 'primary'), E('span','pill', shaNote())) )));
  const cards=E('div','cards');
  for(const s of STAGE.stages){
    const liveName = readStageNameFromRom(rom, s);
    const mmc3Tag = (rom && isMMC3Split(rom, s.id)) ? ' · MMC3 4-Band' : '';
    const card=add(E('div','card'),E('small','', 'Stage'+mmc3Tag),E('strong','',liveName),E('small','', 'ID '+s.id));
    card.append(btn('Open',()=>{selectedStage=s.id; switchPage('stages');}));
    cards.append(card);
  }
  main.append(panel('STEP 2 — Choose a stage', cards));
}

let selectedStage=STAGE.stages[0].id;
function stagesPage(){
  const s=STAGES[selectedStage] || STAGE.stages[0]; selectedStage=s.id;
  const mmc3Act = !!(rom && isMMC3Split(rom, s.id));
  main.append(title('Stages / Backgrounds','Real preview from the loaded ROM. Edit palette/name, then download the ROM.'));
  const sel=E('select'); for(const st of STAGE.stages){ const o=E('option','',readStageNameFromRom(rom, st)+(rom&&isMMC3Split(rom,st.id)?' ★MMC3':'')); o.value=st.id; if(st.id===s.id) o.selected=true; sel.append(o);} sel.onchange=()=>{selectedStage=sel.value; render();};
  main.append(panel('STEP 1 — Choose stage', sel, add(E('div','toolbar'), E('span','pill',shaNote()), ...(mmc3Act?[E('span','pill','MMC3 4-Band active · 16 colors unlocked')]:[]))));
  const canvas = renderStage(s);
  main.append(panel('STEP 2 — Real NES preview (loaded ROM state)', canvas || E('p','warn','Load a ROM.')));

  // Palette editor (unlock all 16 colors when MMC3 4-Band is active on this stage!)
  const palOff=16+parseInt(s.palettes.prg_offset_hex,16);
  const extraVegas = (s.id==='las_vegas') ? [0x1EEFB, 0x1EF0B, 0x1EF1B] : [];
  const palBox=E('div','palette');
  function rebuildPal(){
    palBox.replaceChildren();
    for(let i=0;i<16;i++){
      const editable = mmc3Act || s.palettes.editable_indices.includes(i);
      const wrap=E('div', editable?'':'lock');
      const sample=E('div','sample');
      const val=(rom?rom[palOff+i]:parseInt(s.palettes.original_16_bytes_hex[i],16)) & 63;
      sample.style.background=`rgb(${NESPAL[val][0]},${NESPAL[val][1]},${NESPAL[val][2]})`;
      const inp=E('select');
      for(let v=0;v<64;v++){ const o=E('option','',v.toString(16).toUpperCase().padStart(2,'0')); o.value=v; if(v===val) o.selected=true; inp.append(o); }
      inp.disabled = !editable || !rom;
      inp.onchange=()=>{
        if(!rom) return;
        const nv=parseInt(inp.value,10)&63;
        rom[palOff+i]=nv;
        if(i%4===0){ rom[palOff+0]=rom[palOff+4]=rom[palOff+8]=rom[palOff+12]=nv; }
        for(const ex of extraVegas){ if(16+ex!==palOff) rom.set(rom.slice(palOff,palOff+16), 16+ex); }
        status('Palette changed (in memory).','ok'); render();
      };
      wrap.append(sample,inp,E('small','hint',i+(inp.disabled?' locked':' editable')));
      palBox.append(wrap);
    }
  }
  rebuildPal();
  main.append(panel('STEP 3 — NES palette (real ROM values)', palBox, E('p','hint', mmc3Act ? 'MMC3 4-Band active: all 16 NES colors (0x00–0x3F) are unlocked. Indices 0/4/8/12 share the universal background color.' : 'NES colors 0x00-0x3F. Locked colors are protected (gameplay/HUD).')));

  // Name editor
  const nameBox=E('div');
  if(s.name.editable){
    const inp=E('input'); inp.maxLength=11;
    inp.value=readStageNameFromRom(rom, s);
    inp.onchange=()=>{
      if(!rom) { status('Load a ROM first.','warn'); return; }
      try{ applyName(s, inp.value.toUpperCase()); status('Name changed.','ok'); render(); }
      catch(e){ status(e.message,'error'); }
    };
    nameBox.append(add(E('div','field'),E('label','', 'Stage name (A-Z space)'), inp));
  } else {
    nameBox.append(E('p','hint','This stage has no independent place-name field.'));
  }
  main.append(panel('STEP 4 — Name', nameBox));

  main.append(panel('STEP 5 — Export', add(E('div','toolbar'),
    btn('⬇ Download modified ROM (.nes)', ()=>{ if(!rom) return status('Load a ROM first.','warn'); download((romName.replace(/\.nes$/i,'')||'spike')+'_modified.nes', new Blob([rom],{type:'application/octet-stream'})); status('ROM downloaded.','ok'); }, 'primary'),
    btn('Reset stage palette', ()=>{ if(!rom) return; const orig=originalRomBytes; if(!orig) return status('Reload the original ROM to fully reset.','warn'); rom.set(orig.slice(palOff,palOff+16), palOff); status('Palette reset.','ok'); render(); })
  ), E('p','hint','Edits are applied in browser memory and exported to a .nes file.')));
}

let originalRomBytes=null;
function applyName(stage, name){
  // Simple name patch for name occurrences that are direct byte-encoded (not map_label glyph rows)
  for(const o of (stage.name.occurrences||[])){
    if(o.context==='map_label') continue; // map labels need glyph mapping; skip in web-simple
    if(o.prg_offset_hex && o.max_bytes){
      const off=16+parseInt(o.prg_offset_hex,16);
      const n=o.max_bytes;
      const clean=name.toUpperCase().replace(/[^A-Z /]/g,'').slice(0,n);
      const padded=clean.padEnd(n,' ');
      const buf=[];
      for(const ch of padded){ buf.push(ch===' '?63:(ch.charCodeAt(0)-65)); }
      rom.set(buf, off);
    }
  }
}

function chrPage(){
  main.append(title('CHR Tiles (sprites/backgrounds)','2bpp pixel editing of CHR banks from the loaded ROM. Load a ROM, pick a bank, click to paint.'));
  if(!rom){ main.append(E('p','warn','Load a ROM first.')); return; }
  const numBanks = Math.max(128, Math.floor((rom.length - 16 - 131072) / 1024));
  let bank=0, tile=0, color=1;
  const bankSel=E('select'); for(let i=0;i<numBanks;i++){ const o=E('option','',`Bank ${i.toString(16).toUpperCase().padStart(2,'0')} (${i})${i>=128?' · MMC3':''}`); o.value=i; bankSel.append(o);}
  const info=E('div','hint','');
  const canvas=E('canvas'); canvas.width=128; canvas.height=128; canvas.style.width='256px'; canvas.style.height='256px'; canvas.style.imageRendering='pixelated'; canvas.style.border='1px solid #456070';
  const tileCanvas=E('canvas'); tileCanvas.width=8; tileCanvas.height=8; tileCanvas.style.width='192px'; tileCanvas.style.height='192px'; tileCanvas.style.imageRendering='pixelated'; tileCanvas.style.border='1px solid #456070';
  const pal=[ [0,0,0],[85,85,85],[170,170,170],[255,255,255] ];
  function drawBank(){
    const ctx=canvas.getContext('2d'); const img=ctx.createImageData(128,128);
    const base=16+131072 + bank*1024;
    for(let t=0;t<64;t++){
      const pix=decodeTile(rom.slice(base+t*16, base+t*16+16));
      const tx=(t%8)*16, ty=Math.floor(t/8)*16;
      for(let y=0;y<8;y++) for(let x=0;x<8;x++){
        const c=pal[pix[y*8+x]];
        for(let dy=0;dy<2;dy++) for(let dx=0;dx<2;dx++){
          const idx=((ty+y*2+dy)*128 + (tx+x*2+dx))*4;
          img.data[idx]=c[0]; img.data[idx+1]=c[1]; img.data[idx+2]=c[2]; img.data[idx+3]=255;
        }
      }
    }
    ctx.putImageData(img,0,0);
    // highlight
    ctx.strokeStyle='#b9f86a'; ctx.lineWidth=1; ctx.strokeRect((tile%8)*16+0.5, Math.floor(tile/8)*16+0.5, 15,15);
    drawTile();
  }
  function drawTile(){
    const ctx=tileCanvas.getContext('2d'); const img=ctx.createImageData(8,8);
    const base=16+131072 + bank*1024 + tile*16;
    const pix=decodeTile(rom.slice(base,base+16));
    for(let i=0;i<64;i++){ const c=pal[pix[i]]; img.data[i*4]=c[0]; img.data[i*4+1]=c[1]; img.data[i*4+2]=c[2]; img.data[i*4+3]=255; }
    ctx.putImageData(img,0,0);
    info.textContent=`Bank ${bank} (0x${bank.toString(16).toUpperCase()}) — tile ${tile} (0x${tile.toString(16).toUpperCase()}) — active color ${color}`;
  }
  canvas.onclick=(e)=>{ const r=canvas.getBoundingClientRect(); const x=Math.floor((e.clientX-r.left)/r.width*128); const y=Math.floor((e.clientY-r.top)/r.height*128); tile=Math.floor(y/16)*8 + Math.floor(x/16); if(tile>63) tile=63; drawBank(); };
  tileCanvas.onclick=(e)=>{ const r=tileCanvas.getBoundingClientRect(); const x=Math.floor((e.clientX-r.left)/r.width*8); const y=Math.floor((e.clientY-r.top)/r.height*8); const base=16+131072 + bank*1024 + tile*16; const pix=decodeTile(rom.slice(base,base+16)); pix[y*8+x]=color; rom.set(encodeTile(pix), base); drawBank(); status('Tile changed.','ok'); };
  bankSel.onchange=()=>{ bank=parseInt(bankSel.value,10); tile=0; drawBank(); };
  const colorsBox=add(E('div','toolbar'));
  for(let i=0;i<4;i++){ const b=btn(String(i),()=>{color=i;},''); b.style.background=`rgb(${pal[i][0]},${pal[i][1]},${pal[i][2]})`; b.style.color=i<2?'#fff':'#000'; colorsBox.append(b); }
  drawBank();
  main.append(panel('STEP 1 — CHR bank ('+numBanks+' banks in ROM)', bankSel, info, add(E('div','toolbar'),canvas,tileCanvas), E('div','label','Paint color'), colorsBox, E('p','hint','Click a tile in the bank, then click a pixel in the large tile to paint it.')));
  main.append(panel('STEP 2 — Export', btn('⬇ Download modified ROM (.nes)', ()=>{ download((romName.replace(/\.nes$/i,'')||'spike')+'_modified.nes', new Blob([rom],{type:'application/octet-stream'})); status('ROM downloaded.','ok'); }, 'primary')));
}

function applyIpsBytes(orig, patch){
  if(patch.length<8 || String.fromCharCode(...patch.slice(0,5))!=='PATCH') throw new Error('Invalid IPS file (missing PATCH header)');
  let out=new Uint8Array(orig);
  let i=5;
  while(i+3<=patch.length){
    if(patch[i]===0x45 && patch[i+1]===0x4F && patch[i+2]===0x46) return out; // EOF
    if(i+5>patch.length) throw new Error('Truncated IPS record');
    const addr=(patch[i]<<16)|(patch[i+1]<<8)|patch[i+2];
    const size=(patch[i+3]<<8)|patch[i+4];
    i+=5;
    if(size===0){
      if(i+3>patch.length) throw new Error('Truncated IPS RLE record');
      const rleLen=(patch[i]<<8)|patch[i+1];
      const val=patch[i+2]; i+=3;
      if(addr+rleLen>out.length){ const next=new Uint8Array(addr+rleLen); next.set(out); out=next; }
      out.fill(val, addr, addr+rleLen);
    }else{
      if(i+size>patch.length) throw new Error('Truncated IPS payload');
      if(addr+size>out.length){ const next=new Uint8Array(addr+size); next.set(out); out=next; }
      out.set(patch.slice(i, i+size), addr);
      i+=size;
    }
  }
  throw new Error('Invalid IPS file (missing EOF)');
}

function patcherPage(){
  main.append(title('IPS Patcher (Online)','Apply any .ips patch (including 384 KiB MMC3 4-Band 256 KiB CHR expansion patches) to your legal original.nes ROM directly in your browser.'));
  const romInfo=E('span','pill', shaNote());
  const ipsInp=E('input'); ipsInp.type='file'; ipsInp.accept='.ips';
  const outMsg=E('div','hint','1) Load your base original.nes ROM. 2) Select a .ips patch file. 3) Click "Apply IPS & Load into Editor" to preview stages and download the patched .nes ROM.');
  const applyBtn=btn('⚡ Apply IPS patch & load ROM',async()=>{
    if(!rom) return status('Load your base .nes ROM first.','warn');
    if(!ipsInp.files[0]) return status('Choose a .ips patch file first.','warn');
    try{
      const f=ipsInp.files[0];
      const pBytes=new Uint8Array(await f.arrayBuffer());
      const patched=applyIpsBytes(rom, pBytes);
      rom=patched;
      romName=(f.name.replace(/\.ips$/i,'')||'super_spike_patched')+'.nes';
      originalRomBytes=new Uint8Array(patched);
      const mmc3Active=STAGE.stages.filter(s=>isMMC3Split(rom,s.id)).map(s=>readStageNameFromRom(rom,s));
      $('#sourceStatus').textContent='Patched ROM · '+romName;
      outMsg.textContent=`✅ IPS applied cleanly! Output size: ${patched.length} bytes (${Math.floor((patched.length-16-131072)/1024)} KiB CHR).`+(mmc3Active.length?` MMC3 4-Band stages detected (${mmc3Active.length}): ${mmc3Active.join(', ')}.`:'');
      outMsg.className='result-text ok';
      status('IPS patch applied! Preview stages or download the patched ROM.','ok');
      romInfo.textContent=shaNote();
    }catch(err){ outMsg.textContent=err.message; outMsg.className='result-text error'; status(err.message,'error'); }
  },'primary');
  const dlBtn=btn('⬇ Download patched ROM (.nes)',()=>{
    if(!rom) return status('Load and patch a ROM first.','warn');
    download(romName.endsWith('.nes')?romName:(romName+'.nes'), new Blob([rom],{type:'application/octet-stream'}));
    status('Patched ROM downloaded.','ok');
  });
  const qcBtn=btn('⚜️ Apply Built-in Quebec Map & 50 Cities Patch',async()=>{
    if(!rom) return status('Load your base .nes ROM first.','warn');
    try{
      const resp=await fetch('./quebec_map_50cities.ips');
      if(!resp.ok) throw new Error('Could not fetch built-in quebec_map_50cities.ips');
      const pBytes=new Uint8Array(await resp.arrayBuffer());
      const patched=applyIpsBytes(rom, pBytes);
      rom=patched;
      romName=(romName.replace(/\.nes$/i,'')||'super_spike')+'_quebec50.nes';
      originalRomBytes=new Uint8Array(patched);
      $('#sourceStatus').textContent='Patched ROM · '+romName;
      outMsg.textContent=`✅ Built-in Quebec Map & 50 Cities patch applied! All 50 Quebec cities (default 1P: MONTREAL, 2P: QUEBEC) and cursor pins are now active. Click Download patched ROM (.nes)!`;
      outMsg.className='result-text ok';
      status('Quebec Map & 50 Cities patch applied! Download your .nes ROM.','ok');
      romInfo.textContent=shaNote();
    }catch(err){ outMsg.textContent=err.message; outMsg.className='result-text error'; status(err.message,'error'); }
  },'primary');
  main.append(panel('STEP 1 — Base ROM', add(E('div','toolbar'), btn('📥 Load base ROM (.nes)',()=>$('#romFile').click(),'primary'), romInfo)));
  main.append(panel('STEP 2 — Built-in Quebec Map & 50 Cities Patch (1-Click)', E('p','hint','Replaces the USA State Select screen with the Quebec map, 50 geographically localized Quebec cities, accented glyphs, and relocated circuit pins (100% physical NES compatible).'), add(E('div','toolbar'),qcBtn,dlBtn)));
  main.append(panel('STEP 3 — Or Select Custom .ips Patch File', add(E('div','field'),E('label','','IPS Patch file (.ips)'),ipsInp), add(E('div','toolbar'),applyBtn,dlBtn,btn('Preview patched Stages →',()=>switchPage('stages'))), outMsg));
}

// --- Pure-JS NES 2A03 Music Player & Browser Audio-to-NES Converter (PRG Banks 0-1, $8A00) ---
function listRomTracks(romBytes){
  const b01=romBytes.slice(16,16+16384);
  const raw=[]; const seen=new Map(); const starts=new Set();
  for(let sid=1;sid<=44;sid++){
    const ptr=b01[0x0A00+(sid-1)*2]|(b01[0x0A00+(sid-1)*2+1]<<8);
    if(ptr<0x8A00||ptr>=0xC000) continue;
    const off=ptr-0x8000; const hdr0=b01[off]; const kind=hdr0>=0x80?'bgm':'sfx';
    let y=1; if(b01[off+y]>=0x80) y+=2;
    const chs=[];
    while(off+y<b01.length && b01[off+y]<0x80 && chs.length<8){
      chs.push([b01[off+y], b01[off+y+1]|(b01[off+y+2]<<8)]); y+=3;
    }
    const aliasOf=seen.has(ptr)?seen.get(ptr):null;
    if(aliasOf===null){ seen.set(ptr,sid); starts.add(ptr); }
    raw.push({id:sid, ptr, kind, chs, aliasOf});
  }
  const sorted=[...starts].sort((a,b)=>a-b);
  const spans=new Map();
  for(let i=0;i<sorted.length;i++) spans.set(sorted[i],[sorted[i], i+1<sorted.length?sorted[i+1]:0xBEDE]);
  return raw.map(r=>{
    const [st,en]=spans.get(r.ptr);
    return {...r, prgStart:st-0x8000, maxBytes:en-st, editable:r.aliasOf===null && r.kind==='bgm' && (en-st)>=120};
  });
}

function getNesFreqs(romBytes){
  const b01=romBytes.slice(16,16+16384);
  const out=new Float32Array(64);
  for(let i=0;i<64;i++){ const p=b01[0x08F8+i]|(b01[0x0939+i]<<8); out[i]=1789773.0/(16.0*(p+1)); }
  return out;
}

function synthTrackWavBlob(romBytes, trackId, maxSec=14.0){
  const b01=romBytes.slice(16,16+16384);
  const freqs=getNesFreqs(romBytes);
  const ptr=b01[0x0A00+(trackId-1)*2]|(b01[0x0A00+(trackId-1)*2+1]<<8);
  const off=ptr-0x8000; const kind=b01[off]>=0x80?'bgm':'sfx';
  let y=1; if(b01[off+y]>=0x80) y+=2;
  const state=new Map();
  while(off+y<b01.length && b01[off+y]<0x80 && state.size<8){
    const ch=b01[off+y], sp=b01[off+y+1]|(b01[off+y+2]<<8);
    state.set(ch,{pc:sp,active:true,wait:1,dur:8,tr:0,duty:2,vol:10,gate:240,nf:0,el:0,freq:0,muted:true,nk:1,l1:0,l2:0,ret:null});
    y+=3;
  }
  let tempo=kind==='bgm'?0x80:0xFF, acc=0;
  const maxFrames=kind==='sfx'?150:Math.round(maxSec*60);
  const rb=pc=>(pc>=0x8000&&pc<0xC000)?b01[pc-0x8000]:0xD3;
  function stepCh(ch,st){
    const isSfx=ch>=4;
    for(let g=0;g<64&&st.active;g++){
      const op=rb(st.pc++);
      if(op<0x40){ if(isSfx){st.wait=Math.max(1,op);return;} st.dur=Math.max(1,op); }
      else if(op<0xC0){
        if(isSfx){ st.freq=(ch&3)!==3?freqs[op&63]:1; st.nk=op&15; st.muted=false; st.el=0; continue; }
        const n=(op+st.tr)&63; let mod=0; if(op>=0x80) mod=rb(st.pc++);
        const ct=ch&3;
        st.freq=ct===2?freqs[n]*0.5:(ct===3?1:freqs[n]); st.nk=n&15; st.muted=false;
        st.wait=Math.max(1,st.dur); st.nf=(mod&0x80)?st.wait+2:Math.max(1,Math.round(st.wait*st.gate/256)); st.el=0; return;
      }else{
        if(op===0xC0||op===0xC1){const v=rb(st.pc++); st.freq=(ch&3)!==3?freqs[v&63]:1; st.nk=v&15; st.muted=false; st.el=0;}
        else if([0xC2,0xC3,0xC6,0xC8,0xD4,0xD9,0xDA].includes(op)) st.pc++;
        else if(op===0xC4){const v=rb(st.pc++); st.duty=(v>>6)&3; st.vol=(v&15)||8;}
        else if(op===0xC5){const v=rb(st.pc++); st.vol=Math.max(2,Math.min(15,st.vol+(v>=128?v-256:v)));}
        else if(op===0xC7){st.gate=Math.max(32,rb(st.pc++));}
        else if(op===0xC9){st.muted=true; st.wait=Math.max(1,st.dur); st.nf=0; return;}
        else if(op===0xCB){st.muted=true;}
        else if(op===0xCC){tempo=Math.max(24,rb(st.pc++));}
        else if(op===0xCD){st.pc+=2;}
        else if(op===0xCE||op===0xCF){
          const cnt=rb(st.pc++), lo=rb(st.pc++), hi=rb(st.pc++);
          const k=op===0xCE?'l1':'l2'; if(st[k]===0) st[k]=cnt; st[k]--; if(st[k]>0) st.pc=lo|(hi<<8);
        }
        else if(op===0xD0){const lo=rb(st.pc++), hi=rb(st.pc++); st.pc=lo|(hi<<8);}
        else if(op===0xD1){const lo=rb(st.pc++), hi=rb(st.pc++); st.ret=st.pc; st.pc=lo|(hi<<8);}
        else if(op===0xD2){if(st.ret!==null){st.pc=st.ret;st.ret=null;}else{st.active=false;return;}}
        else if(op===0xD3||op===0xD5){st.active=false;st.muted=true;return;}
        else if(op===0xD8){const v=rb(st.pc++); st.tr=v>=128?v-256:v;}
        else if(op===0xDB){st.pc+=3;}
        else if(![0xCA,0xD6,0xD7,0xDC,0xDD].includes(op)){st.active=false;return;}
      }
    }
  }
  const sr=22050, spf=Math.round(sr/60), frames=[];
  for(let f=0;f<maxFrames;f++){
    for(const [ch,st] of state){ if(ch>=4&&st.active){ if(--st.wait<=0) stepCh(ch,st); st.el++; } }
    acc+=tempo;
    if(acc>=256){ acc-=256; for(const [ch,st] of state){ if(ch<4&&st.active){ if(--st.wait<=0) stepCh(ch,st); st.el++; } } }
    let any=false; const snap={};
    for(const [ch,st] of state){
      if(st.active){ any=true; if(!st.muted && !(ch<4&&st.nf>0&&st.el>st.nf)) snap[ch&3]=[st.freq,st.duty,st.vol,st.el,st.nk]; }
    }
    if(!any) break;
    frames.push(snap);
  }
  const total=Math.max(spf, frames.length*spf);
  const mix=new Float32Array(total);
  const ph=[0,0,0], duties=[0.125,0.25,0.5,0.25];
  let seed=1989;
  const rnd=()=>{seed=(seed*1664525+1013904223)>>>0; return (seed/0x80000000)-1;};
  for(let fi=0;fi<frames.length;fi++){
    const snap=frames[fi], base=fi*spf;
    for(let i=0;i<spf;i++){
      let v=0;
      for(let c=0;c<2;c++) if(snap[c]){
        const [fq,du,vol,el]=snap[c];
        if(fq>=35&&fq<=7500){ ph[c]=(ph[c]+fq/sr)%1; v+=(ph[c]<duties[du&3]?1:-1)*0.22*Math.max(0.28,Math.exp(-el*0.075))*(vol/15); }
      }
      if(snap[2]){ const fq=snap[2][0]; if(fq>=28&&fq<=4000){ ph[2]=(ph[2]+fq/sr)%1; v+=(Math.round((1-4*Math.abs(ph[2]-0.5))*7.5)/7.5)*0.28; } }
      if(snap[3]){ const el=snap[3][3], nk=snap[3][4]; if(el<6) v+=rnd()*0.18*Math.exp(-el*(nk===1?0.75:0.45)); }
      mix[base+i]=v;
    }
  }
  // Encode 16-bit mono WAV
  const buf=new ArrayBuffer(44+total*2), dv=new DataView(buf);
  const ws=(o,s)=>{for(let i=0;i<s.length;i++)dv.setUint8(o+i,s.charCodeAt(i));};
  ws(0,'RIFF'); dv.setUint32(4,36+total*2,true); ws(8,'WAVE'); ws(12,'fmt ');
  dv.setUint32(16,16,true); dv.setUint16(20,1,true); dv.setUint16(22,1,true);
  dv.setUint32(24,sr,true); dv.setUint32(28,sr*2,true); dv.setUint16(32,2,true); dv.setUint16(34,16,true);
  ws(36,'data'); dv.setUint32(40,total*2,true);
  let pk=0.01; for(let i=0;i<total;i++) pk=Math.max(pk,Math.abs(mix[i]));
  const sc=0.88/Math.max(pk,0.9);
  for(let i=0;i<total;i++) dv.setInt16(44+i*2, Math.max(-32767,Math.min(32767,Math.round(mix[i]*sc*32767))), true);
  return new Blob([buf],{type:'audio/wav'});
}

function musicPage(){
  main.append(title('Music & Sound (NES 2A03)','Listen to all 44 real BGM & SFX tracks directly from your loaded .nes ROM via pure-JS 2A03 synthesis, or convert an audio file (MP3/WAV/OGG) into playable NES music.'));
  if(!rom){ main.append(E('p','warn','Load a .nes ROM first.')); return; }
  const tracks=listRomTracks(rom);
  const player=E('audio'); player.controls=true; player.style.width='100%';
  const nowLbl=E('div','hint','Click Play on any BGM or SFX track below.');
  let curUrl=null;
  function playId(id, label){
    const blob=synthTrackWavBlob(rom, id, 14.0);
    if(curUrl) URL.revokeObjectURL(curUrl);
    curUrl=URL.createObjectURL(blob);
    player.src=curUrl; player.play().catch(()=>{});
    nowLbl.textContent='▶ Playing NES 2A03: '+label;
  }
  main.append(panel('STEP 1 — Real NES 2A03 Audio Player', player, nowLbl));

  // Browser audio-to-NES converter using Web Audio decodeAudioData + autocorrelation pitch tracking
  const editables=tracks.filter(t=>t.editable);
  const tgtSel=E('select');
  for(const t of editables){ const o=E('option','',`BGM ${String(t.id).padStart(2,'0')} (${t.maxBytes} bytes budget)`); o.value=t.id; tgtSel.append(o); }
  const audInp=E('input'); audInp.type='file'; audInp.accept='audio/*,.mp3,.wav,.ogg';
  const convStatus=E('div','hint','Select an MP3/WAV/OGG file to transcribe lead melody + bass into native NES 2A03 bytecode.');
  const convBtn=btn('🎵 Convert audio → NES & patch ROM',async()=>{
    if(!audInp.files[0]) return status('Select an audio file first.','warn');
    convStatus.textContent='Decoding and transcribing audio in browser…';
    try{
      const ac=new (window.AudioContext||window.webkitAudioContext)();
      const ab=await ac.decodeAudioData(await audInp.files[0].arrayBuffer());
      const ch0=ab.getChannelData(0), sr=ab.sampleRate;
      const freqs=getNesFreqs(rom);
      const stepSec=0.125, stepN=Math.round(sr*stepSec), maxSteps=Math.min(140, Math.floor(ch0.length/stepN));
      const p1=[], tri=[];
      function autoPitch(seg, fMin, fMax){
        let rms=0; for(let i=0;i<seg.length;i++) rms+=seg[i]*seg[i];
        if(Math.sqrt(rms/seg.length)<0.03) return null;
        const lagMin=Math.max(4,Math.floor(sr/fMax)), lagMax=Math.min(seg.length>>1,Math.ceil(sr/fMin));
        let bestLag=-1, bestC=0;
        for(let lag=lagMin;lag<=lagMax;lag++){
          let c=0; for(let i=0;i<seg.length-lag;i+=2) c+=seg[i]*seg[i+lag];
          if(c>bestC){bestC=c; bestLag=lag;}
        }
        return bestLag>0 ? sr/bestLag : null;
      }
      for(let s=0;s<maxSteps;s++){
        const seg=ch0.subarray(s*stepN, Math.min(ch0.length, s*stepN+Math.min(stepN,2048)));
        const fLead=autoPitch(seg, 210, 1400);
        const fBass=autoPitch(seg, 60, 230);
        const mapF=(f,mul)=>{ if(!f) return null; let bi=0,bd=1e9; for(let k=6;k<60;k++){const d=Math.abs(Math.log2(freqs[k]/(f*mul))); if(d<bd){bd=d;bi=k;}} return bi; };
        p1.push(mapF(fLead,1)); tri.push(mapF(fBass,2));
      }
      const tid=parseInt(tgtSel.value,10);
      const tr=editables.find(x=>x.id===tid);
      const baseCpu=tr.ptr, budget=tr.maxBytes;
      function enc(arr, startCpu, hdr){
        const b=[...hdr]; const lCpu=startCpu+b.length; let cd=-1, i=0;
        while(i<arr.length){
          const v=arr[i]; let j=i+1; while(j<arr.length&&arr[j]===v&&(j-i+1)*4<=60) j++;
          const d=(j-i)*4; if(cd!==d){b.push(d);cd=d;} b.push(v===null?0xC9:(0x40|(v&63))); i=j;
        }
        b.push(0xD0, lCpu&255, lCpu>>8); return b;
      }
      let bestBlob=null;
      for(let L=p1.length;L>=8;L-=4){
        const h0=[0xD8,0,0xCC,0x85,0xCD,0x97,0x8A,0xDB,0x0C,0x28,0xC8,0xC4,0x31,0xC7,0xF0];
        const h2=[0xD8,0,0xC7,0xC0];
        const c0=baseCpu+8, s0=enc(p1.slice(0,L), c0, h0);
        const c2=c0+s0.length, s2=enc(tri.slice(0,L), c2, h2);
        const hdr=[0x80, 0, c0&255, c0>>8, 2, c2&255, c2>>8, 0xFF];
        const full=[...hdr,...s0,...s2];
        if(full.length<=budget){ bestBlob=full; break; }
      }
      if(!bestBlob) throw new Error('Audio does not fit in track budget');
      const padded=new Uint8Array(budget); padded.set(bestBlob);
      rom.set(padded, 16+tr.prgStart);
      playId(tid, `BGM ${String(tid).padStart(2,'0')} (converted ${audInp.files[0].name})`);
      convStatus.textContent=`✅ Converted into BGM ${String(tid).padStart(2,'0')} (${bestBlob.length}/${budget} bytes). Download modified ROM to save!`;
      convStatus.className='result-text ok';
      status('Converted audio written to ROM in memory!','ok');
      ac.close().catch(()=>{});
    }catch(err){ convStatus.textContent=err.message; convStatus.className='result-text error'; status(err.message,'error'); }
  },'primary');
  const undoConvBtn=btn('↶ Restore original track',()=>{
    const tid=parseInt(tgtSel.value,10);
    const tr=editables.find(x=>x.id===tid);
    if(!tr||!originalRomBytes) return;
    rom.set(originalRomBytes.subarray(16+tr.prgStart, 16+tr.prgStart+tr.maxBytes), 16+tr.prgStart);
    playId(tid, `BGM ${String(tid).padStart(2,'0')} (restored)`);
    convStatus.textContent=`Restored original BGM ${String(tid).padStart(2,'0')} from loaded ROM.`;
    convStatus.className='hint';
    status('Track restored to original ROM audio.','ok');
  });
  main.append(panel('STEP 2 — Convert Audio File → NES Track (in browser)', add(E('div','field'),E('label','','Target BGM track'),tgtSel), add(E('div','field'),E('label','','Audio file (MP3/WAV/OGG)'),audInp), add(E('div','toolbar'),convBtn,undoConvBtn), convStatus));

  const list=E('div','list');
  for(const t of tracks){
    const label=(t.kind==='bgm'?`BGM ${String(t.id).padStart(2,'0')}`:`SFX ${String(t.id-20).padStart(2,'0')}`)+(t.aliasOf?` (alias #${t.aliasOf})`:'');
    list.append(add(E('div','team-row'),
      add(E('div'), E('b','',label), E('div','hint',`0x${t.ptr.toString(16).toUpperCase()} · ${t.maxBytes} bytes · ch [${t.chs.map(x=>x[0]).join(',')}]`)),
      E('span','pill',t.kind.toUpperCase()),
      btn('▶ Play',()=>playId(t.id,label),'primary')
    ));
  }
  main.append(panel('STEP 3 — All 44 ROM Tracks (BGM & SFX)', list));
}

function render(){ main.replaceChildren(); if(page==='home') home(); else if(page==='stages') stagesPage(); else if(page==='chr') chrPage(); else if(page==='music') musicPage(); else if(page==='patcher') patcherPage(); else { main.append(title('Page','Use the menu on the left.')); } }

// ROM loading
$('#romFile').onchange=async(e)=>{
  const f=e.target.files[0]; if(!f) return;
  const buf=new Uint8Array(await f.arrayBuffer());
  rom=buf; romName=f.name; originalRomBytes=new Uint8Array(buf); // for reset reference (loaded state)
  status(`ROM loaded: ${f.name} (${buf.length} bytes) — real ROM state shown.`, 'ok');
  $('#sourceStatus').textContent = 'ROM loaded · ' + f.name;
  render();
  e.target.value='';
};

$('#saveProject').onclick=()=>{ download('spike_project.json', new Blob([JSON.stringify(project,null,2)],{type:'application/json'})); };
$('#loadProject').onclick=()=>$('#projectFile').click();
$('#projectFile').onchange=async e=>{ const f=e.target.files[0]; if(!f) return; try{ project={...fresh(),...JSON.parse(await f.text())}; status('Project loaded','ok'); render(); }catch(err){ status(err.message,'error'); } e.target.value=''; };
$('#build').onclick=()=>{ if(!rom) return status('Load a ROM first.','warn'); download((romName.replace(/\.nes$/i,'')||'spike')+'_modified.nes', new Blob([rom],{type:'application/octet-stream'})); status('Modified ROM downloaded.','ok'); };

render();
