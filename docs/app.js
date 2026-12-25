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

// --- Online Assembled Metasprite Studio (PRG Bank 4 $8048 + 4-palette Referee) ---
function getStateCharMaps() {
  if (!getStateCharMaps._c) {
    const enc = { ' ': 0x48, '.': 0xEA, "'": 0xEF, '-': 0xF4, '\u00C9': 0xF6, '\u00C8': 0xEB, '\u00CE': 0xF5, '\u00D4': 0xED };
    for (let i = 0; i < 26; i++) enc[String.fromCharCode(65 + i)] = 0xC0 + i;
    const dec = Object.fromEntries(Object.entries(enc).map(([k, v]) => [v, k]));
    getStateCharMaps._c = { enc, dec };
  }
  return getStateCharMaps._c;
}

function readRomCities(romBytes) {
  const { dec } = getStateCharMaps();
  const out = [];
  for (let i = 0; i < 50; i++) {
    const ptrOff = 16 + 0x1D50C + 2 * (0x14 + i);
    const cpu = romBytes[ptrOff] | (romBytes[ptrOff + 1] << 8);
    const noff = 16 + 0x1C000 + (cpu - 0xC000);
    let name = '';
    for (let j = 0; j < 14; j++) name += dec[romBytes[noff + j]] || ' ';
    const aoff = 16 + 0x1DD59 + 3 * i;
    const abbr = String.fromCharCode(romBytes[aoff], romBytes[aoff + 1]).replace(/[^A-Z]/g, 'A');
    const oy = romBytes[16 + 0x1D41D + 2 * i], ox = romBytes[16 + 0x1D41E + 2 * i];
    out.push({ index: i, name: name.trim(), abbr, x: ox + 4, y: oy + 5 });
  }
  return out;
}

function writeRomCity(romBytes, idx, name, abbr, x, y) {
  const { enc } = getStateCharMaps();
  const ptrOff = 16 + 0x1D50C + 2 * (0x14 + idx);
  const cpu = romBytes[ptrOff] | (romBytes[ptrOff + 1] << 8);
  const noff = 16 + 0x1C000 + (cpu - 0xC000);
  const clean = (name || '').toUpperCase().slice(0, 14);
  for (let j = 0; j < 14; j++) romBytes[noff + j] = enc[clean[j]] ?? 0x48;
  romBytes[noff + 14] = 0xFF;
  const aClean = ((abbr || 'QC').toUpperCase().replace(/[^A-Z]/g, '') + 'AA').slice(0, 2);
  const aoff = 16 + 0x1DD59 + 3 * idx;
  romBytes[aoff] = aClean.charCodeAt(0);
  romBytes[aoff + 1] = aClean.charCodeAt(1);
  romBytes[16 + 0x1D41D + 2 * idx] = Math.max(59, Math.min(155, Math.round(y) - 5));
  romBytes[16 + 0x1D41E + 2 * idx] = Math.max(20, Math.min(228, Math.round(x) - 4));
}

function decodeMetaspritePosesJs(romBytes) {
  const b4 = romBytes.subarray(16 + 4 * 8192, 16 + 6 * 8192);
  const s8 = v => (v >= 128 ? v - 256 : v);
  const victoryIds = new Set([23, 29, 30, 31]), skipDups = new Set([14, 15, 28]);
  const t0 = 0x8048 - 0x8000;
  const match = [], victory = [];
  for (let idx = 0; idx < 32; idx++) {
    if (skipDups.has(idx)) continue;
    const pt = b4[t0 + idx * 6] | (b4[t0 + idx * 6 + 1] << 8);
    const pa = b4[t0 + idx * 6 + 2] | (b4[t0 + idx * 6 + 3] << 8);
    const px = b4[t0 + idx * 6 + 4] | (b4[t0 + idx * 6 + 5] << 8);
    if (pt < 0x8000 || pt >= 0xC000) break;
    const cnt = b4[pt - 0x8000];
    if (!cnt || cnt > 32) break;
    const sprites = [];
    let minX = 999, maxX = -999, minY = 999, maxY = -999;
    for (let k = 0; k < cnt; k++) {
      const tid = b4[pt - 0x8000 + 1 + k] & 0x7F;
      const attr = b4[pa - 0x8000 + k];
      const dx = s8(b4[px - 0x8000 + 2 * k]), sy = -s8(b4[px - 0x8000 + 2 * k + 1]);
      minX = Math.min(minX, dx); maxX = Math.max(maxX, dx + 8);
      minY = Math.min(minY, sy); maxY = Math.max(maxY, sy + 8);
      sprites.push({ tile: tid, pal: attr & 3, hflip: !!(attr & 0x40), vflip: !!(attr & 0x80), dx, sy });
    }
    const entry = { id: idx, name: `Pose ${String(idx).padStart(2, '0')}`, width: maxX - minX + 8, height: maxY - minY + 8, ox: 4 - minX, oy: 4 - minY, sprites };
    (victoryIds.has(idx) ? victory : match).push(entry);
  }
  const refRaw = [
    [104,92,0x08,3],[112,92,0x09,3],[120,92,0x0A,3],[128,92,0x0B,3],
    [104,100,0x18,3],[112,100,0x19,0],[120,100,0x1A,0],[128,100,0x1B,3],[136,100,0x3C,3],[144,100,0x1E,2],[152,100,0x1F,2],
    [104,108,0x28,3],[112,108,0x29,2],[120,108,0x2A,2],[128,108,0x2B,3],[136,108,0x2D,3],[144,108,0x2E,2],[152,108,0x2F,2],
    [104,116,0x38,3],[112,116,0x39,2],[120,116,0x3A,2],[128,116,0x3B,3],[136,116,0x3D,3],[144,116,0x3E,2],
    [104,124,0x49,1],[112,124,0x4A,1],[120,124,0x4B,2],[128,124,0x4C,1],[136,124,0x4D,2],[144,124,0x4E,2],
    [96,132,0x58,1],[104,132,0x59,1],[112,132,0x5A,1],[120,132,0x5B,1],[128,132,0x5C,1],[136,132,0x5D,2],[144,132,0x5E,2],
  ];
  const rMinX = Math.min(...refRaw.map(r => r[0])), rMaxX = Math.max(...refRaw.map(r => r[0] + 8));
  const rMinY = Math.min(...refRaw.map(r => r[1])), rMaxY = Math.max(...refRaw.map(r => r[1] + 8));
  const referee = [{ id: 0, name: 'Referee / PLAY & POINT Girl', width: rMaxX - rMinX + 8, height: rMaxY - rMinY + 8, ox: 4, oy: 4, sprites: refRaw.map(([x, y, tile, pal]) => ({ tile, pal, hflip: false, vflip: false, dx: x - rMinX, sy: y - rMinY })) }];
  return { match, victory, referee };
}

let webSprCharIdx = 0, webSprPoseId = 0, webSprColor = 1;
function spritesPage() {
  main.append(title('Sprites & Characters Studio (Online)', 'Paint directly on assembled characters (all 8 players, Victory poses & 4-palette Referee Girl) or convert any image onto a sprite pose in your browser.'));
  if (!rom) { main.append(E('p', 'warn', 'Load a .nes ROM first.')); return; }
  const decoded = decodeMetaspritePosesJs(rom);
  const chars = [
    { name: 'Player 1 (George / Billy)', bank: 64, set: 'match', pal0: [0x0F,0x06,0x14,0x35], pal1: [0x0F,0x06,0x27,0x35] },
    { name: 'Player 2 (Murphy / Jimmy)', bank: 80, set: 'match', pal0: [0x0F,0x06,0x14,0x35], pal1: [0x0F,0x06,0x27,0x35] },
    { name: 'Team B (Al / John)', bank: 82, set: 'match', pal0: [0x0F,0x03,0x12,0x37], pal1: [0x0F,0x06,0x27,0x35] },
    { name: 'Team C (Ed / Michael)', bank: 84, set: 'match', pal0: [0x0F,0x03,0x12,0x37], pal1: [0x0F,0x06,0x27,0x35] },
    { name: 'Opponents 1 (USA Circuit)', bank: 86, set: 'match', pal0: [0x0F,0x03,0x12,0x37], pal1: [0x0F,0x06,0x27,0x35] },
    { name: 'Opponents 2 (World Cup)', bank: 90, set: 'match', pal0: [0x0F,0x03,0x12,0x37], pal1: [0x0F,0x06,0x27,0x35] },
    { name: 'Referee / PLAY & POINT Girl (4-Pal)', bank: 104, set: 'referee', pal0: [0x0F,0x12,0x06,0x36], pal1: [0x0F,0x35,0x25,0x36], pal2: [0x0F,0x26,0x16,0x36], pal3: [0x0F,0x26,0x37,0x2A] },
    { name: 'Victory / Celebrations', bank: 110, set: 'victory', pal0: [0x0F,0x06,0x14,0x35], pal1: [0x0F,0x06,0x27,0x35] },
  ];
  let ch = chars[webSprCharIdx] || chars[0];
  const getPoses = () => decoded[ch.set] || decoded.match;
  const chrOff = (bank, tid) => 16 + 131072 + bank * 1024 + tid * 16;
  const getPx = (bank, tid, tx, ty) => {
    const o = chrOff(bank, tid);
    return ((rom[o + ty] >> (7 - tx)) & 1) | (((rom[o + 8 + ty] >> (7 - tx)) & 1) << 1);
  };
  const setPx = (bank, tid, tx, ty, val) => {
    const o = chrOff(bank, tid), m = 1 << (7 - tx);
    rom[o + ty] = (val & 1) ? (rom[o + ty] | m) : (rom[o + ty] & ~m);
    rom[o + 8 + ty] = (val & 2) ? (rom[o + 8 + ty] | m) : (rom[o + 8 + ty] & ~m);
  };
  const charSel = E('select');
  chars.forEach((c, i) => { const o = E('option', '', `${c.name} (Banks ${c.bank}+${c.bank + 1})`); o.value = i; charSel.append(o); });
  charSel.value = String(webSprCharIdx);
  charSel.onchange = () => { webSprCharIdx = +charSel.value; webSprPoseId = 0; render(); };

  const poseList = getPoses();
  let pose = poseList.find(p => p.id === webSprPoseId) || poseList[0];
  webSprPoseId = pose.id;
  const poseSel = E('select');
  poseList.forEach(p => { const o = E('option', '', `${p.name} (${p.width}x${p.height})`); o.value = p.id; poseSel.append(o); });
  poseSel.value = String(webSprPoseId);
  poseSel.onchange = () => { webSprPoseId = +poseSel.value; pose = poseList.find(p => p.id === webSprPoseId) || poseList[0]; drawPose(); };

  const cv = E('canvas');
  const pals = [ch.pal0, ch.pal1, ch.pal2 || ch.pal0, ch.pal3 || ch.pal1].map(arr => arr.map(v => PAL[v & 63] || [0, 0, 0]));
  function drawPose() {
    cv.width = pose.width; cv.height = pose.height;
    const g = cv.getContext('2d');
    for (let y = 0; y < pose.height; y++) for (let x = 0; x < pose.width; x++) { g.fillStyle = ((x + y) % 2 === 0) ? '#151f29' : '#0f171f'; g.fillRect(x, y, 1, 1); }
    for (let k = pose.sprites.length - 1; k >= 0; k--) {
      const sp = pose.sprites[k], pal = pals[sp.pal & 3];
      for (let py = 0; py < 8; py++) for (let px = 0; px < 8; px++) {
        const v = getPx(ch.bank, sp.tile, sp.hflip ? 7 - px : px, sp.vflip ? 7 - py : py);
        if (!v) continue;
        g.fillStyle = `rgb(${pal[v].join(',')})`;
        g.fillRect(pose.ox + sp.dx + px, pose.oy + sp.sy + py, 1, 1);
      }
    }
  }
  function paint(e) {
    const r = cv.getBoundingClientRect();
    const x = Math.floor((e.clientX - r.left) * pose.width / r.width), y = Math.floor((e.clientY - r.top) * pose.height / r.height);
    for (const sp of pose.sprites) {
      const lx = x - (pose.ox + sp.dx), ly = y - (pose.oy + sp.sy);
      if (lx >= 0 && lx < 8 && ly >= 0 && ly < 8) {
        setPx(ch.bank, sp.tile, sp.hflip ? 7 - lx : lx, sp.vflip ? 7 - ly : ly, webSprColor);
        drawPose(); status('Sprite updated in ROM memory — click Download ROM to save.', 'ok'); return;
      }
    }
  }
  cv.onpointerdown = e => { cv.setPointerCapture(e.pointerId); paint(e); };
  cv.onpointermove = e => { if (e.buttons === 1) paint(e); };

  const swBox = E('div', 'swatches');
  ['0 · Eraser', '1 · Outline', '2 · Detail', '3 · Skin/Light'].forEach((lbl, i) => {
    const chip = E('span', 'brush-chip');
    chip.style.background = i === 0 ? 'repeating-conic-gradient(#334155 0% 25%, #0f172a 0% 50%) 50%/10px 10px' : `linear-gradient(135deg, rgb(${pals[1][i].join(',')}) 50%, rgb(${pals[0][i].join(',')}) 50%)`;
    const b = add(E('button', 'brush-btn' + (i === webSprColor ? ' chosen' : '')), chip, E('span', '', lbl));
    b.type = 'button';
    b.onclick = () => { webSprColor = i; [...swBox.children].forEach((n, k) => n.classList.toggle('chosen', k === i)); };
    swBox.append(b);
  });

  const impInp = E('input'); impInp.type = 'file'; impInp.accept = 'image/png,image/jpeg,image/webp';
  const convBtn = btn('🖼️ Convert image to NES sprite', async () => {
    if (!impInp.files[0]) return status('Select an image file first.', 'warn');
    try {
      const im = await img(URL.createObjectURL(impInp.files[0]));
      const tmp = E('canvas'); tmp.width = pose.width; tmp.height = pose.height;
      const tg = tmp.getContext('2d'); tg.imageSmoothingEnabled = false;
      const sc = Math.min(pose.width / im.width, pose.height / im.height);
      const nw = Math.max(1, Math.round(im.width * sc)), nh = Math.max(1, Math.round(im.height * sc));
      tg.drawImage(im, Math.floor((pose.width - nw) / 2), Math.floor((pose.height - nh) / 2), nw, nh);
      const d = tg.getImageData(0, 0, pose.width, pose.height).data;
      const bgR = d[0], bgG = d[1], bgB = d[2], hasAlpha = Array.from({ length: pose.width * pose.height }, (_, k) => d[k * 4 + 3]).some(a => a < 128);
      for (let y = 0; y < pose.height; y++) for (let x = 0; x < pose.width; x++) {
        for (const sp of pose.sprites) {
          const lx = x - (pose.ox + sp.dx), ly = y - (pose.oy + sp.sy);
          if (lx >= 0 && lx < 8 && ly >= 0 && ly < 8) {
            const o = (y * pose.width + x) * 4;
            const isBg = d[o + 3] < 128 || (!hasAlpha && Math.hypot(d[o] - bgR, d[o + 1] - bgG, d[o + 2] - bgB) < 42);
            let v = 0;
            if (!isBg) {
              const pal = pals[sp.pal & 3];
              let best = 1, bd = 1e9;
              for (let ci = 1; ci < 4; ci++) { const dist = (d[o] - pal[ci][0]) ** 2 + (d[o + 1] - pal[ci][1]) ** 2 + (d[o + 2] - pal[ci][2]) ** 2; if (dist < bd) { bd = dist; best = ci; } }
              v = best;
            }
            setPx(ch.bank, sp.tile, sp.hflip ? 7 - lx : lx, sp.vflip ? 7 - ly : ly, v);
            break;
          }
        }
      }
      drawPose(); status('Image converted onto NES sprite pose!', 'ok');
    } catch (err) { status(err.message, 'error'); }
  }, 'primary');
  const resetCharBtn = btn('↶ Restore character from loaded ROM', () => {
    if (!originalRomBytes) return;
    const o = 16 + 131072 + ch.bank * 1024;
    rom.set(originalRomBytes.subarray(o, o + 2048), o);
    drawPose(); status('Character restored.', 'ok');
  });

  drawPose();
  main.append(panel('STEP 1 — Assembled Character & Referee Studio',
    add(E('div', 'half'), add(E('div', 'field'), E('label', '', 'Character / Object (2 KiB pair)'), charSel), add(E('div', 'field'), E('label', '', 'Assembled Pose'), poseSel)),
    add(E('div', 'meta-studio'),
      add(E('div', 'meta-canvas-wrap'), cv),
      add(E('div'), E('div', 'label', 'Brush (click / drag directly on sprite)'), swBox, add(E('div', 'sprite-conv-box'), E('b', '', '🖼️ Convert image to NES sprite'), impInp, add(E('div', 'toolbar'), convBtn, resetCharBtn)))
    )
  ));
}

let webMapSelIdx = 26, webMapFilter = '';
function mapPage() {
  main.append(title('Quebec Map & 50 Cities Studio (Online)', 'Apply the built-in Quebec Map & 50 Cities patch in 1 click, then edit any of the 50 city names, 2-letter abbreviations, 1P/2P defaults, or click directly on the map to reposition pins.'));
  if (!rom) { main.append(E('p', 'warn', 'Load a .nes ROM first.')); return; }
  const isQc = ((rom[16 + 0x4302] | (rom[16 + 0x4303] << 8)) === 0xA239);
  const applyQcBtn = btn('⚜️ Apply Built-in Quebec Map & 50 Cities Patch (1-Click)', async () => {
    try {
      const resp = await fetch('./quebec_map_50cities.ips');
      if (!resp.ok) throw new Error('Could not fetch quebec_map_50cities.ips');
      rom = applyIpsBytes(rom, new Uint8Array(await resp.arrayBuffer()));
      romName = (romName.replace(/\.nes$/i, '') || 'super_spike') + '_quebec50.nes';
      $('#sourceStatus').textContent = 'Patched ROM · ' + romName;
      status('Quebec Map & 50 Cities applied to ROM in memory! Click Download ROM to save.', 'ok');
      render();
    } catch (err) { status(err.message, 'error'); }
  }, 'primary');

  const cities = readRomCities(rom);
  let def1 = rom[16 + 0x1C9CB] < 50 ? rom[16 + 0x1C9CB] : 26;
  let def2 = rom[16 + 0x1C9CF] < 50 ? rom[16 + 0x1C9CF] : 30;
  const cv = E('canvas', 'qc-map-canvas'); cv.width = 256; cv.height = 240;
  const info = E('div', 'hint', '');
  let baseIm = null;
  function drawMap() {
    const g = cv.getContext('2d'); g.imageSmoothingEnabled = false;
    g.fillStyle = '#000'; g.fillRect(0, 0, 256, 240);
    if (baseIm) g.drawImage(baseIm, 0, 0, 256, 240);
    g.fillStyle = '#fff'; g.font = 'bold 11px monospace'; g.textAlign = 'center';
    g.fillText(isQc ? 'CHOIX DE REGION' : 'STATE SELECT', 128, 46);
    g.textAlign = 'left';
    g.fillStyle = '#fff'; g.fillText('1P  : ' + (cities[def1]?.name || ''), 48, 184);
    g.fillStyle = '#00d4e0'; g.fillText('2P  : ' + (cities[def2]?.name || ''), 48, 208);
    for (const c of cities) {
      const isSel = c.index === webMapSelIdx, is1 = c.index === def1, is2 = c.index === def2;
      g.beginPath(); g.arc(c.x, c.y, isSel ? 4.2 : (is1 || is2 ? 3.2 : 2.1), 0, 2 * Math.PI);
      g.fillStyle = isSel ? '#ff6b00' : (is1 ? '#ffd700' : (is2 ? '#00f0ff' : '#fff')); g.fill();
      g.lineWidth = isSel ? 1.4 : 0.9; g.strokeStyle = isSel ? '#fff' : '#000'; g.stroke();
    }
    const sc = cities[webMapSelIdx];
    info.textContent = (isQc ? '✅ Quebec Map active in ROM' : '⚠️ Original USA map — click "Apply Built-in Quebec Map" above first') + ` · Selected: #${String(webMapSelIdx + 1).padStart(2, '0')} ${sc.name} (${sc.abbr}) at (${sc.x}, ${sc.y}) — Click map to move pin.`;
  }
  img('./quebec_base_map.png').then(im => { baseIm = im; drawMap(); }).catch(() => drawMap());

  cv.onclick = e => {
    const r = cv.getBoundingClientRect();
    const sx = Math.max(24, Math.min(230, Math.round((e.clientX - r.left) * 256 / r.width)));
    const sy = Math.max(64, Math.min(160, Math.round((e.clientY - r.top) * 240 / r.height)));
    const c = cities[webMapSelIdx]; c.x = sx; c.y = sy;
    writeRomCity(rom, c.index, c.name, c.abbr, c.x, c.y);
    drawMap(); drawList();
    status(`Moved ${c.name} pin to (${sx}, ${sy}) in ROM.`, 'ok');
  };

  const p1Sel = E('select'), p2Sel = E('select');
  cities.forEach(c => {
    const o1 = E('option', '', `${String(c.index + 1).padStart(2, '0')} · ${c.name}`); o1.value = c.index; p1Sel.append(o1);
    const o2 = E('option', '', `${String(c.index + 1).padStart(2, '0')} · ${c.name}`); o2.value = c.index; p2Sel.append(o2);
  });
  p1Sel.value = String(def1); p2Sel.value = String(def2);
  p1Sel.onchange = () => { def1 = +p1Sel.value; rom[16 + 0x1C9CB] = def1; webMapSelIdx = def1; drawMap(); drawList(); };
  p2Sel.onchange = () => { def2 = +p2Sel.value; rom[16 + 0x1C9CF] = def2; drawMap(); drawList(); };

  const searchInp = E('input'); searchInp.placeholder = 'Filter cities (e.g. MONTREAL, QUEBEC, GASPE, THETFORD...)'; searchInp.value = webMapFilter;
  const list = E('div', 'qc-city-list');
  function drawList() {
    list.replaceChildren();
    for (const c of cities) {
      if (webMapFilter && !c.name.toUpperCase().includes(webMapFilter) && !c.abbr.toUpperCase().includes(webMapFilter)) continue;
      const row = E('div', 'qc-city-row' + (c.index === webMapSelIdx ? ' active' : ''));
      const nInp = E('input'); nInp.value = c.name; nInp.maxLength = 14;
      nInp.onchange = () => { c.name = nInp.value.toUpperCase(); writeRomCity(rom, c.index, c.name, c.abbr, c.x, c.y); drawMap(); status(`Renamed #${c.index + 1} to ${c.name}`, 'ok'); };
      const aInp = E('input'); aInp.value = c.abbr; aInp.maxLength = 2;
      aInp.onchange = () => { c.abbr = aInp.value.toUpperCase().replace(/[^A-Z]/g, '').slice(0, 2); writeRomCity(rom, c.index, c.name, c.abbr, c.x, c.y); };
      const xInp = E('input'); xInp.type = 'number'; xInp.min = 24; xInp.max = 230; xInp.value = c.x;
      xInp.onchange = () => { c.x = +xInp.value || c.x; writeRomCity(rom, c.index, c.name, c.abbr, c.x, c.y); drawMap(); };
      const yInp = E('input'); yInp.type = 'number'; yInp.min = 64; yInp.max = 160; yInp.value = c.y;
      yInp.onchange = () => { c.y = +yInp.value || c.y; writeRomCity(rom, c.index, c.name, c.abbr, c.x, c.y); drawMap(); };
      row.append(E('span', 'pill', String(c.index + 1).padStart(2, '0')), nInp, aInp, xInp, yInp, btn('📍', () => { webMapSelIdx = c.index; drawMap(); drawList(); }, c.index === webMapSelIdx ? 'primary' : ''));
      list.append(row);
    }
  }
  searchInp.oninput = () => { webMapFilter = searchInp.value.trim().toUpperCase(); drawList(); };
  drawList();

  main.append(panel('STEP 1 — Apply Built-in Quebec Map & 50 Cities Patch', add(E('div', 'actionbar'), applyQcBtn, btn('⬇ Download patched ROM', () => $('#build').click()))));
  main.append(panel('STEP 2 — Interactive Map & 50 Editable Cities',
    add(E('div', 'qc-studio'),
      add(E('div'), add(E('div', 'previewbox'), cv), info, add(E('div', 'half'), add(E('div', 'field'), E('label', '', 'Default 1P City'), p1Sel), add(E('div', 'field'), E('label', '', 'Default 2P City'), p2Sel))),
      add(E('div'), add(E('div', 'field'), E('label', '', 'Search & Edit 50 Cities (Name 14 chars · Abbr 2 · X · Y · Pin)'), searchInp), list)
    )
  ));
}

function namesPage() {
  main.append(title('50 Cities & State Names (Online)', 'Edit all 50 region/city names (up to 14 characters) and 2-letter victory abbreviations directly in the loaded ROM, synced with the Quebec Map studio.'));
  if (!rom) { main.append(E('p', 'warn', 'Load a .nes ROM first.')); return; }
  const cities = readRomCities(rom);
  const q = E('input'); q.placeholder = 'Filter names or abbreviations...';
  const list = E('div', 'list');
  function draw() {
    const f = q.value.trim().toUpperCase();
    list.replaceChildren();
    for (const c of cities) {
      if (f && !c.name.toUpperCase().includes(f) && !c.abbr.toUpperCase().includes(f)) continue;
      const nInp = E('input'); nInp.value = c.name; nInp.maxLength = 14;
      nInp.onchange = () => { c.name = nInp.value.toUpperCase(); writeRomCity(rom, c.index, c.name, c.abbr, c.x, c.y); status(`Updated #${c.index + 1}: ${c.name}`, 'ok'); };
      const aInp = E('input'); aInp.value = c.abbr; aInp.maxLength = 2;
      aInp.onchange = () => { c.abbr = aInp.value.toUpperCase().replace(/[^A-Z]/g, '').slice(0, 2); writeRomCity(rom, c.index, c.name, c.abbr, c.x, c.y); };
      list.append(add(E('div', 'team-row'), add(E('div'), E('b', '', `${String(c.index + 1).padStart(2, '0')} · ${c.name}`), E('div', 'hint', `Pin (${c.x}, ${c.y})`)), nInp, aInp));
    }
  }
  q.oninput = draw; draw();
  main.append(add(E('div', 'field'), E('label', '', 'Filter'), q), panel('50 Regions / Quebec Cities (Synced with Map)', list));
}

function render(){ main.replaceChildren(); if(page==='home') home(); else if(page==='stages') stagesPage(); else if(page==='sprites') spritesPage(); else if(page==='map') mapPage(); else if(page==='names') namesPage(); else if(page==='chr') chrPage(); else if(page==='music') musicPage(); else if(page==='patcher') patcherPage(); else { main.append(title('Page','Use the menu on the left.')); } }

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
