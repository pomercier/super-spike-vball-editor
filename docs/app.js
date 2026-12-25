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
function download(name,blob){const a=E("a"); a.href=URL.createObjectURL(blob); a.download=name; a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),2000);}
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

function home(){
  main.append(title('Super Spike V\'Ball (NES) Editor','Web version: load your ROM, edit, download the modified ROM. Everything runs in your browser.'));
  main.append(panel('STEP 1 — Load your ROM', add(E('div','bighelp','1. Click \"Load a ROM (.nes)\". 2. Choose a stage. 3. Edit palette/name/tiles. 4. Click \"Download modified ROM\".'),
    add(E('div','toolbar'), btn('📥 Load a ROM (.nes)', ()=>$('#romFile').click(), 'primary'), E('span','pill', shaNote())) )));
  const cards=E('div','cards');
  for(const s of STAGE.stages){ const card=add(E('div','card'),E('small','', 'Terrain'),E('strong','',s.name.original),E('small','', 'ID '+s.id)); card.append(btn('Ouvrir',()=>{selectedStage=s.id; switchPage('stages');})); cards.append(card); }
  main.append(panel('STEP 2 — Choose a stage', cards));
}

let selectedStage=STAGE.stages[0].id;
function stagesPage(){
  const s=STAGES[selectedStage] || STAGE.stages[0]; selectedStage=s.id;
  main.append(title('Stages / Backgrounds','Real preview from the loaded ROM. Edit palette/name, then download the ROM.'));
  const sel=E('select'); for(const st of STAGE.stages){ const o=E('option','',st.name.original); o.value=st.id; if(st.id===s.id) o.selected=true; sel.append(o);} sel.onchange=()=>{selectedStage=sel.value; render();};
  main.append(panel('STEP 1 — Choose stage', sel, E('p','hint',shaNote())));
  const canvas = renderStage(s);
  main.append(panel('STEP 2 — Real NES preview (loaded ROM state)', canvas || E('p','warn','Load a ROM.')));

  // Palette editor
  const palOff=16+parseInt(s.palettes.prg_offset_hex,16);
  const palBox=E('div','palette');
  const curPal = rom ? [...rom.slice(palOff,palOff+16)].map(x=>x.toString(16).padStart(2,'0')) : s.palettes.original_16_bytes_hex.slice();
  function rebuildPal(){
    palBox.replaceChildren();
    for(let i=0;i<16;i++){
      const wrap=E('div', s.palettes.editable_indices.includes(i)?'':'lock');
      const sample=E('div','sample');
      const val=(rom?rom[palOff+i]:parseInt(s.palettes.original_16_bytes_hex[i],16)) & 63;
      sample.style.background=`rgb(${NESPAL[val][0]},${NESPAL[val][1]},${NESPAL[val][2]})`;
      const inp=E('select');
      for(let v=0;v<64;v++){ const o=E('option','',v.toString(16).toUpperCase().padStart(2,'0')); o.value=v; if(v===val) o.selected=true; inp.append(o); }
      inp.disabled = !s.palettes.editable_indices.includes(i) || !rom;
      inp.onchange=()=>{ if(!rom) return; rom[palOff+i]=parseInt(inp.value,10); sample.style.background=`rgb(${NESPAL[rom[palOff+i]][0]},${NESPAL[rom[palOff+i]][1]},${NESPAL[rom[palOff+i]][2]})`; status('Palette changed (in memory).','ok'); render(); };
      wrap.append(sample,inp,E('small','hint',i+(inp.disabled?' fixe':' modifiable')));
      palBox.append(wrap);
    }
  }
  rebuildPal();
  main.append(panel('STEP 3 — NES palette (real edit)', palBox, E('p','hint','NES colors 0x00-0x3F. Locked colors are protected (gameplay/HUD).')));

  // Name editor
  const nameBox=E('div');
  if(s.name.editable){
    const inp=E('input'); inp.maxLength=11;
    // read actual name from ROM when available
    let romNameVal = s.name.original;
    if(rom){
      try{
        for(const o of (s.name.occurrences||[])){
          if(o.context==='map_label') continue;
          if(o.prg_offset_hex && o.max_bytes){
            const off=16+parseInt(o.prg_offset_hex,16); const n=o.max_bytes;
            let name=''; let ok=true;
            for(let i=0;i<n;i++){ const b=rom[off+i]; if(b===63) name+=' '; else if(b<=25) name+=String.fromCharCode(65+b); else { ok=false; break; } }
            if(ok && name.trim()) { romNameVal=name.trimEnd(); break; }
          }
        }
      }catch(e){}
    }
    inp.value=romNameVal;
    inp.onchange=()=>{
      if(!rom) { status('Load a ROM first.','warn'); return; }
      try{ applyName(s, inp.value.toUpperCase()); status('Name changed.','ok'); }
      catch(e){ status(e.message,'error'); }
    };
    nameBox.append(add(E('div','field'),E('label','', 'Stage name (A-Z space)'), inp));
  } else {
    nameBox.append(E('p','hint','This stage has no independent place-name field.'));
  }
  main.append(panel('STEP 4 — Name', nameBox));

  main.append(panel('STEP 5 — Export', add(E('div','toolbar'),
    btn('⬇ Download modified ROM (.nes)', ()=>{ if(!rom) return status('Load a ROM first.','warn'); download((romName.replace(/\.nes$/i,'')||'spike')+'_modifiee.nes', new Blob([rom],{type:'application/octet-stream'})); status('ROM downloaded.','ok'); }, 'primary'),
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
  main.append(title('CHR Tiles (sprites/backgrounds)','2bpp pixel editing of CHR banks. Load a ROM, pick a bank, click to paint.'));
  if(!rom){ main.append(E('p','warn','Load a ROM first.')); return; }
  let bank=0, tile=0, color=1;
  const bankSel=E('select'); for(let i=0;i<128;i++){ const o=E('option','',`Banque ${i.toString(16).toUpperCase().padStart(2,'0')} (${i})`); o.value=i; bankSel.append(o);}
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
  main.append(panel('STEP 1 — CHR bank', bankSel, info, add(E('div','toolbar'),canvas,tileCanvas), E('div','label','Paint color'), colorsBox, E('p','hint','Click a tile in the bank, then click a pixel in the large tile to paint it.')));
  main.append(panel('PARTIE 2 — Exporter', btn('⬇ Download modified ROM (.nes)', ()=>{ download((romName.replace(/\.nes$/i,'')||'spike')+'_modifiee.nes', new Blob([rom],{type:'application/octet-stream'})); status('ROM downloaded.','ok'); }, 'primary')));
}

function render(){ main.replaceChildren(); if(page==='home') home(); else if(page==='stages') stagesPage(); else if(page==='chr') chrPage(); else { main.append(title('Page','Use the menu on the left.')); } }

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
$('#build').onclick=()=>{ if(!rom) return status('Load a ROM first.','warn'); download((romName.replace(/\.nes$/i,'')||'spike')+'_modifiee.nes', new Blob([rom],{type:'application/octet-stream'})); status('Modified ROM downloaded.','ok'); };

render();
