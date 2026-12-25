"use strict";
const $=s=>document.querySelector(s), main=$("#main");
let optimizedPreview=null,autoOptimizeImport=true;let revision=0;let cat=null,project=null,page="home",selection={stages:null,screens:null},hist=[],future=[],busy=false,lastCompile=null,viewSeq=0;
const clone=x=>JSON.parse(JSON.stringify(x));
const E=(tag,cls,text)=>{let n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
const add=(p,...nodes)=>{for(let n of nodes)if(n)p.append(n);return p;};
function btn(text,fn,cls=""){let b=E("button",cls,text);b.type="button";b.onclick=fn;return b}
function field(label,control){return add(E("div","field"),E("label","",label),control)}
function input(value,change,max){let n=E("input");n.value=value??"";if(max)n.maxLength=max;n.onchange=()=>change(n.value);return n}
function select(options,value,change){let s=E("select");for(let [v,l] of options){let o=E("option","",l);o.value=v;s.append(o)}s.value=value;s.onchange=()=>change(s.value);return s}
function checkbox(label,checked,cb){let n=E("input");n.type="checkbox";n.checked=checked;n.onchange=()=>cb(n.checked);return add(E("label"),n,document.createTextNode(" "+label))}
function panel(title,...content){return add(E("section","panel"),E("h2","",title),...content)}
function title(a,b){return add(E("div"),E("div","eyebrow","Studio de personnalisation / local"),E("h1","",a),E("p","",b))}
function status(s,kind=""){let n=$("#footStatus");n.textContent=s;n.className=kind}
function counts(){let n=["teams","affiliations","stages","screens","chr","prg"].reduce((s,k)=>s+Object.keys(project[k]||{}).length,0)+(project.quebec_map?.enabled?1:0);$("#counts").textContent=n+" entrées personnalisées · aucun changement source";$("#undo").disabled=!hist.length;$("#redo").disabled=!future.length}
function defaultQuebecMap(){
  const qp=cat?.quebec_preset;
  if(!qp) return null;
  return {
    enabled:true,
    title:qp.default_title||"CHOIX DE RÉGION",
    default_1p:qp.active_in_rom?qp.rom_default_1p:qp.default_1p,
    default_2p:qp.active_in_rom?qp.rom_default_2p:qp.default_2p,
    cities:clone(qp.active_in_rom?qp.rom_cities:qp.default_cities),
  };
}
function fresh(){return {source_sha256:cat.sha,teams:{},affiliations:{},stages:{},screens:{},chr:{},prg:{},quebec_map:defaultQuebecMap(),expert:false}}
function edit(fn,refresh=false){revision++;hist.push(clone(project));if(hist.length>24)hist.shift();future=[];fn(project);lastCompile=null;counts();if(refresh)render()}
function set(key,id,k,v){edit(p=>{p[key][id]??={};p[key][id][k]=v})}
async function api(path,body){let r=await fetch(path,body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});if(!r.ok){let d;try{d=await r.json()}catch{}throw Error(d?.error||r.statusText)}return r.json()}
function download(name,blob){let a=E("a");a.href=URL.createObjectURL(blob);a.download=name;a.style.display="none";document.body.append(a);a.click();setTimeout(()=>{a.remove();URL.revokeObjectURL(a.href)},10000)}
function b64Blob(s,type){return new Blob([Uint8Array.from(atob(s),c=>c.charCodeAt(0))],{type})}
function bytesToB64(u8){let out="";const CHUNK=8192;for(let i=0;i<u8.length;i+=CHUNK)out+=String.fromCharCode(...u8.subarray(i,i+CHUNK));return btoa(out)}
function updateSourceBadge(){let el=$("#sourceStatus");if(!el||!cat)return;el.textContent=cat.is_original?"Source vérifiée · original.nes":("ROM chargée · "+cat.rom_name+(cat.chr_bank_count>128?" (MMC3 256 Kio)":""))}
function fileURL(f){return new Promise((res,rej)=>{let r=new FileReader();r.onload=()=>res(r.result);r.onerror=rej;r.readAsDataURL(f)})}
async function img(src){return new Promise((res,rej)=>{let i=new Image();i.onload=()=>res(i);i.onerror=()=>rej(Error("Image illisible"));i.src=src})}
function switchPage(p){page=p;for(let n of document.querySelectorAll("nav button"))n.classList.toggle("active",n.dataset.page===p);render()}
function render(){viewSeq++;main.replaceChildren();if(page==="home")home();if(page==="teams")teams();if(page==="stages")resourcePage("stage");if(page==="screens")resourcePage("screen");if(page==="sprites")spritesPage();if(page==="chr")chrPage();if(page==="music")musicPage();if(page==="arch")archPage()}
function home(){
 main.append(title("Modifier Super Spike V'Ball (NES)","Éditeur local simple : tu modifies, tu prévisualises en rendu NES réel, puis tu compiles une nouvelle ROM. L'original n'est jamais modifié."));
 main.append(E("div","bighelp","GUIDE RAPIDE : 1) Clique sur « 1. Décors (terrains) » à gauche. 2) Choisis un terrain. 3) Importe une image. 4) Clique sur « Prévisualiser le rendu NES » pour voir le résultat réel (pixels/tiles/palettes NES). 5) Quand c'est bon, clique en haut sur « ⬇ Compiler la ROM »."));
 let steps=add(E("div","steps"),
  add(E("div","step"),E("b","","Étape 1 — Choisir"),E("span","","Ouvre Décors, Sprites, Carte/écrans, Textes ou Musique dans le menu de gauche.")),
  add(E("div","step"),E("b","","Étape 2 — Modifier"),E("span","","Importe une image (décor) ou édite les tuiles (sprites). Le moteur adapte aux contraintes NES.")),
  add(E("div","step"),E("b","","Étape 3 — Prévisualiser"),E("span","","Le bouton de prévisualisation montre le rendu PPU 2C02 réel (ce que la NES affichera).")),
  add(E("div","step"),E("b","","Étape 4 — Compiler"),E("span","","Clique « ⬇ Compiler la ROM » en haut. Tu obtiens la ROM .nes et un patch IPS."))
 );
 main.append(panel("Comment faire (dans l'ordre)",steps));
 let cards=E("div","cards");
 for(let [num,label,more,p,btnLabel] of [
  ["9","Décors / terrains","Changer l'image du stade/fond","stages","Ouvrir les décors"],
  ["OBJ","Sprites / personnages","Modifier joueurs, balle, objets (tuiles CHR)","sprites","Ouvrir les sprites"],
  ["12","Carte & écrans","Carte, portraits, écrans d'intro","screens","Ouvrir les écrans"],
  ["Texte","Noms / équipes","Noms d'équipes, pays, abréviations","teams","Ouvrir les textes"],
  ["PRG","Musique / sons","Exporter/importer banques audio (expert, même taille)","music","Ouvrir musique"],
  ["CHR","Tuiles brutes (avancé)","Édition pixel des 8192 tuiles","chr","Ouvrir CHR avancé"]
 ]) cards.append(add(E("div","card"),E("small","",label),E("strong","",num),E("small","",more),btn(btnLabel,()=>switchPage(p),"primary")));
 main.append(cards);
 main.append(panel("Important (compatibilité vraie NES)",E("p","","✅ La prévisualisation utilise le rendu NES réel (tuiles 8×8, palettes NES, attributs 16×16)."),E("p","","✅ La ROM originale n'est jamais modifiée. Le projet sauvegarde seulement tes changements."),E("p","warn","⚠️ La NES a des limites : 4 couleurs par bloc 16×16, nombre de tuiles limité. Si une image est trop complexe, le moteur refuse ou simplifie selon le mode."),E("p","warn","⚠️ Musique/PRG : mode expert, remplacement même taille uniquement. Teste dans FCEUX après compilation.")));
 let activeStages=cat.stages.filter(s=>s.mmc3_active).map(s=>s.name);
 let romTools=add(E("div","toolbar"),btn("📥 Charger une ROM (.nes)",()=>$("#romFile").click(),"primary"),...(cat.is_original?[]:[btn("↺ Revenir à original.nes",async()=>{try{await api("/api/rom/reset",{});cat=await api("/api/catalog");updateSourceBadge();status("ROM réinitialisée sur original.nes.","ok");render()}catch(e){status(e.message,"error")}})]));
 main.append(panel("ROM actuellement affichée dans l'éditeur",E("p","",cat.is_original?"ROM source : original.nes (128 Kio PRG + 128 Kio CHR)":"ROM modifiée active : "+cat.rom_name+" ("+cat.chr_bank_count+" banques CHR · "+(activeStages.length?"MMC3 4-Bandes actif sur : "+activeStages.join(", "):"format standard")+")"),E("p","digest","ROM active : "+cat.rom_sha),romTools,E("p","hint","Tous les ateliers (terrains, palettes, écrans, noms, sprites, CHR, PRG et Infos ROM) lisent désormais directement cette ROM.")));
}
function teams(){
 main.append(title("Équipes, noms et villes du Québec","Modifier les duos, les adversaires et les 50 villes du Québec liées à la carte de sélection (noms jusqu'à 14 caractères avec accents É È Î Ô et abréviations 2 lettres pour l'écran Victoire)."));
 let q=E("input");q.placeholder="Filtrer les noms ou villes (ex: MONTRÉAL, QUÉBEC, THETFORD…)";let l=E("div","list"),a=E("div","list");
 const ensureQc=()=>{
  if(project.quebec_map&&Array.isArray(project.quebec_map.cities)&&project.quebec_map.cities.length===50) return project.quebec_map;
  const qp=cat.quebec_preset;
  if(!qp) return null;
  return {
    enabled:true,
    title:qp.default_title||"CHOIX DE RÉGION",
    default_1p:qp.active_in_rom?qp.rom_default_1p:qp.default_1p,
    default_2p:qp.active_in_rom?qp.rom_default_2p:qp.default_2p,
    cities:clone(qp.active_in_rom?qp.rom_cities:qp.default_cities),
  };
 };
 function redraw(){let filter=q.value.toUpperCase();l.replaceChildren();a.replaceChildren();
 for(let t of cat.teams.filter(t=>t.name.includes(filter)||t.id.toUpperCase().includes(filter))){
  let cur=project.teams[t.id]||{},n=input(cur.name??t.name,v=>set("teams",t.id,"name",v.toUpperCase())),abbr=t.abbreviation===null?E("span","hint","—"):input(cur.abbr??t.abbreviation,v=>set("teams",t.id,"abbr",v.toUpperCase()),3);
  l.append(add(E("div","team-row"),add(E("div"),E("b","",t.name),E("div","hint",t.category==="playable"?"Limites: "+t.limits.join(" / ")+" · conserver /":"Largeur: "+t.limits[0]+" colonnes")),n,abbr));
 }
 const qc=ensureQc();
 if(qc){
  for(const c of qc.cities){
   if(filter&&!c.name.toUpperCase().includes(filter)&&!c.abbr.toUpperCase().includes(filter)) continue;
   const defTag=(c.index===qc.default_1p?" · 1P par défaut":(c.index===qc.default_2p?" · 2P par défaut":""));
   a.append(add(E("div","team-row"),
    add(E("div"),E("b","",String(c.index+1).padStart(2,"0")+" · "+c.name),E("div","hint","Pin ("+c.x+", "+c.y+")"+defTag)),
    input(c.name,v=>{
     const next=clone(ensureQc()); next.enabled=true; next.cities[c.index].name=v.toUpperCase();
     edit(p=>{p.quebec_map=next;}); status("Ville #"+(c.index+1)+" renommée en « "+v.toUpperCase()+" » (synchronisée avec la carte du Québec).","ok");
    },14),
    input(c.abbr,v=>{
     const next=clone(ensureQc()); next.enabled=true; next.cities[c.index].abbr=v.toUpperCase().replace(/[^A-Z]/g,"").slice(0,2);
     edit(p=>{p.quebec_map=next;}); status("Abréviation de "+next.cities[c.index].name+" mise à jour.","ok");
    },2)
   ));
  }
 }else{
  for(let t of cat.affiliations.filter(t=>t.name.includes(filter)||t.abbr.includes(filter))){
   let cur=project.affiliations[t.id]||{};a.append(add(E("div","team-row"),E("b","",t.name),input(cur.name??t.name,v=>set("affiliations",t.id,"name",v.toUpperCase()),14),input(cur.abbr??t.abbr,v=>set("affiliations",t.id,"abbr",v.toUpperCase()),2)))
  }
 }};q.oninput=redraw;
 const syncNote=E("p","hint","Toutes les modifications ici sont directement synchronisées avec l'atelier « 3. Carte & écrans » (Carte du Québec et positions des 50 pins).");
 main.append(field("Filtre",q),panel("Duos et Coupe du monde",l),panel("Villes du Québec — 50 emplacements liés à la carte",syncNote,a));redraw()
}
function makePalette(data,safe,change){
 let root=E("div","palette");
 for(let i=0;i<16;i++){let v=parseInt(data[i],16),sm=E("div","sample");sm.style.backgroundColor="rgb("+cat.palette[v].join(",")+")";let sel=select(cat.palette.map((c,k)=>[k.toString(16).padStart(2,"0"),k.toString(16).toUpperCase().padStart(2,"0")]),data[i],x=>{data[i]=x;sm.style.backgroundColor="rgb("+cat.palette[parseInt(x,16)].join(",")+")";change([...data])});sel.disabled=!safe.includes(i);root.append(add(E("div",sel.disabled?"lock":""),sm,sel,E("small","hint",i+(sel.disabled?" · fixe":" · libre"))))}
 return root
}
async function resourcePage(kind){
 const key=kind==="stage"?"stages":"screens",items=kind==="stage"?cat.stages:cat.groups;
 let id=selection[key]||items[0].id;selection[key]=id;let s=items.find(x=>x.id===id),cur=project[key][id]||{},seq=viewSeq,context=s.contexts?.[0]?.id;
 main.append(title(kind==="stage"?"Atelier des terrains":"Carte, portraits et illustrations",kind==="stage"?"Neuf décors panoramiques. Les zones de gameplay restent verrouillées.":"Douze groupes d'écrans, avec les curseurs et la navigation préservés en mode sûr."));
 let chooser=select(items.map(x=>[x.id,x.name+(x.mmc3_active?" ★MMC3":"")+(x.indices?" · "+x.indices.join(","):"")]),id,v=>{selection[key]=v;render()});
 let summary=add(E("div","toolbar"),E("span","pill",s.slots+" tuiles autorisées"),E("span","pill",kind==="stage"?"512×240":"256×240"),E("span","pill",kind==="stage"?"392 px visibles":s.contexts.length+" contexte(s)"),...(s.mmc3_active?[E("span","pill","MMC3 4-Bandes actif · CHR "+s.mmc3_chr_base+"–"+(s.mmc3_chr_base+7))]:[]));
 main.append(field("Ressource",chooser),summary);

 // --- PATCH INTÉGRÉ CARTE DU QUÉBEC & 50 VILLES (MODIFIABLE) ---
 let qcLiveCanvas=null, qcLiveActive=false;
 if(kind==="screen"&&id==="map"&&cat.quebec_preset){
  const qp=cat.quebec_preset;
  const makeDefaultQc=()=>({
    enabled:true,
    title:qp.default_title||"CHOIX DE RÉGION",
    default_1p:qp.active_in_rom?qp.rom_default_1p:qp.default_1p,
    default_2p:qp.active_in_rom?qp.rom_default_2p:qp.default_2p,
    cities:clone(qp.active_in_rom?qp.rom_cities:qp.default_cities),
  });
  let qcState=project.quebec_map?clone(project.quebec_map):makeDefaultQc();
  if(!project.quebec_map){ project.quebec_map=clone(qcState); counts(); }
  qcLiveActive=!!qcState.enabled;
  let qcSelIdx=qcState.default_1p??26;
  let qcFilter="";
  let qcBaseImg=null;
  const qcCanvas=E("canvas","qc-map-canvas"); qcCanvas.width=256; qcCanvas.height=240;
  qcLiveCanvas=qcCanvas;
  const qcInfo=E("div","hint","");
  const qcList=E("div","qc-city-list");
  const commitQc=(refreshAll=false)=>{
    qcLiveActive=!!qcState.enabled;
    edit(p=>{p.quebec_map=clone(qcState);}, refreshAll);
  };
  const drawQcMap=()=>{
    const ctx=qcCanvas.getContext("2d");
    ctx.imageSmoothingEnabled=false;
    ctx.fillStyle="#000"; ctx.fillRect(0,0,256,240);
    if(qcBaseImg) ctx.drawImage(qcBaseImg,0,0,256,240);
    // Title & 1P/2P labels preview
    ctx.fillStyle="#fff"; ctx.font="bold 11px monospace"; ctx.textAlign="center";
    ctx.fillText(qcState.title||"CHOIX DE RÉGION",128,46);
    const c1=qcState.cities[qcState.default_1p]||qcState.cities[0];
    const c2=qcState.cities[qcState.default_2p]||qcState.cities[1];
    ctx.textAlign="left";
    ctx.fillStyle="#fff"; ctx.fillText("1P  : "+(c1?.name||""),48,184);
    ctx.fillStyle="#00d4e0"; ctx.fillText("2P  : "+(c2?.name||""),48,208);
    // Draw all 50 city pins
    for(const c of qcState.cities){
      const isSel=c.index===qcSelIdx, is1=c.index===qcState.default_1p, is2=c.index===qcState.default_2p;
      ctx.beginPath();
      ctx.arc(c.x, c.y, isSel?4.2:(is1||is2?3.2:2.1), 0, 2*Math.PI);
      ctx.fillStyle=isSel?"#ff6b00":(is1?"#ffd700":(is2?"#00f0ff":"#ffffff"));
      ctx.fill();
      ctx.lineWidth=isSel?1.4:0.9;
      ctx.strokeStyle=isSel?"#ffffff":"#000000";
      ctx.stroke();
    }
    const selC=qcState.cities[qcSelIdx];
    qcInfo.textContent=(qcState.enabled?"✅ Patch Québec ACTIF":"⬜ Patch Québec inactif")+" · Ville sélectionnée : #"+String(qcSelIdx+1).padStart(2,"0")+" "+selC.name+" ("+selC.abbr+") à X="+selC.x+", Y="+selC.y+" — Clique sur la carte pour déplacer son pin.";
    if(typeof refresh==="function") refresh();
  };
  img("/api/quebec/base-map").then(im=>{if(seq!==viewSeq)return;qcBaseImg=im;drawQcMap();}).catch(()=>{});

  const p1Sel=select(qcState.cities.map(c=>[String(c.index),String(c.index+1).padStart(2,"0")+" · "+c.name]),String(qcState.default_1p),v=>{
    qcState.enabled=true; qcState.default_1p=+v; qcSelIdx=+v; enableChk.querySelector("input").checked=true; commitQc(); drawQcMap(); drawQcList();
  });
  const p2Sel=select(qcState.cities.map(c=>[String(c.index),String(c.index+1).padStart(2,"0")+" · "+c.name]),String(qcState.default_2p),v=>{
    qcState.enabled=true; qcState.default_2p=+v; enableChk.querySelector("input").checked=true; commitQc(); drawQcMap(); drawQcList();
  });
  const refreshDefaultDropdowns=()=>{
    for(const [sel,val] of [[p1Sel,qcState.default_1p],[p2Sel,qcState.default_2p]]){
      sel.replaceChildren();
      for(const c of qcState.cities){const o=E("option","",String(c.index+1).padStart(2,"0")+" · "+c.name); o.value=String(c.index); sel.append(o);}
      sel.value=String(val);
    }
  };
  const titleInp=input(qcState.title,v=>{
    qcState.enabled=true; qcState.title=v.toUpperCase(); enableChk.querySelector("input").checked=true; commitQc(); drawQcMap();
  },24);
  const enableChk=checkbox("Activer le patch Carte du Québec (50 villes localisées + CHOIX DE RÉGION)",!!qcState.enabled,v=>{
    qcState.enabled=v; commitQc(); drawQcMap();
    status(v?"Patch Carte du Québec (50 villes) activé — clique « ▶ COMPILER LA ROM » pour l'appliquer.":"Patch Carte du Québec désactivé dans le projet.","ok");
  });
  const resetQcBtn=btn("↶ Réinitialiser les 50 villes du Québec par défaut",()=>{
    qcState={enabled:true,title:qp.default_title,default_1p:qp.default_1p,default_2p:qp.default_2p,cities:clone(qp.default_cities)};
    qcSelIdx=qp.default_1p;
    enableChk.querySelector("input").checked=true;
    titleInp.value=qcState.title;
    refreshDefaultDropdowns(); commitQc(); drawQcMap(); drawQcList();
    status("50 villes du Québec par défaut restaurées (1P: MONTRÉAL, 2P: QUÉBEC).","ok");
  });
  const searchInp=E("input"); searchInp.placeholder="Filtrer une ville (ex: MONTRÉAL, QUÉBEC, GASPÉ, THETFORD…)";
  searchInp.oninput=()=>{qcFilter=searchInp.value.trim().toUpperCase(); drawQcList();};

  qcCanvas.onclick=e=>{
    const r=qcCanvas.getBoundingClientRect();
    const sx=Math.max(24,Math.min(230,Math.round((e.clientX-r.left)*256/r.width)));
    const sy=Math.max(64,Math.min(160,Math.round((e.clientY-r.top)*240/r.height)));
    const c=qcState.cities[qcSelIdx];
    c.x=sx; c.y=sy; qcState.enabled=true; enableChk.querySelector("input").checked=true;
    commitQc(); drawQcMap(); drawQcList();
    status("Pin de "+c.name+" déplacé à ("+sx+", "+sy+").","ok");
  };

  function drawQcList(){
    qcList.replaceChildren();
    for(const c of qcState.cities){
      if(qcFilter&&!c.name.toUpperCase().includes(qcFilter)&&!c.abbr.toUpperCase().includes(qcFilter)) continue;
      const row=E("div","qc-city-row"+(c.index===qcSelIdx?" active":""));
      const idxLbl=E("span","pill",String(c.index+1).padStart(2,"0"));
      const nameInp=input(c.name,v=>{
        c.name=v.toUpperCase(); qcState.enabled=true; enableChk.querySelector("input").checked=true;
        refreshDefaultDropdowns(); commitQc(); drawQcMap();
      },14);
      const abbrInp=input(c.abbr,v=>{
        c.abbr=v.toUpperCase().replace(/[^A-Z]/g,"").slice(0,2); qcState.enabled=true; enableChk.querySelector("input").checked=true;
        commitQc();
      },2);
      const xInp=E("input"); xInp.type="number"; xInp.min=24; xInp.max=230; xInp.value=c.x; xInp.title="X (24–230)";
      xInp.onchange=()=>{c.x=Math.max(24,Math.min(230,+xInp.value||c.x)); qcState.enabled=true; enableChk.querySelector("input").checked=true; commitQc(); drawQcMap();};
      const yInp=E("input"); yInp.type="number"; yInp.min=64; yInp.max=160; yInp.value=c.y; yInp.title="Y (64–160)";
      yInp.onchange=()=>{c.y=Math.max(64,Math.min(160,+yInp.value||c.y)); qcState.enabled=true; enableChk.querySelector("input").checked=true; commitQc(); drawQcMap();};
      const pinBtn=btn("📍",()=>{qcSelIdx=c.index; drawQcMap(); drawQcList();},c.index===qcSelIdx?"primary":"");
      pinBtn.title="Sélectionner pour placer le pin au clic sur la carte";
      row.append(idxLbl, nameInp, abbrInp, xInp, yInp, pinBtn);
      qcList.append(row);
    }
  }
  drawQcList();

  main.append(panel("⚜️ Patch intégré — Carte du Québec & 50 villes (modifiable)",
    add(E("div","actionbar"), enableChk, resetQcBtn),
    add(E("div","qc-studio"),
      add(E("div"),
        add(E("div","previewbox"), qcCanvas),
        qcInfo,
        add(E("div","half"), field("Ville par défaut 1P", p1Sel), field("Ville par défaut 2P", p2Sel)),
        field("Titre de l'écran (max 24 car.)", titleInp)
      ),
      add(E("div"),
        field("Rechercher / modifier les 50 villes (Nom 14 car. · Abrév. 2 car. · X · Y · 📍)", searchInp),
        qcList
      )
    )
  ));
 }
 let canvas=E("canvas"),box=add(E("div","previewbox"),canvas),ctx=canvas.getContext("2d"),source=null,preview=null,mask=null,overlay=null,showMask=false,grid=false,camera=false,scroll=0,drawMode=false,erase=false,brush=0x30,width=kind==="stage"?512:256,height=240;
 let refURL="/api/resource/"+kind+"/"+id+"/ref",maskURL="/api/resource/"+kind+"/"+id+"/mask",image_kind=cur.image_kind||(kind==="stage"?"panorama":"photo");
 let out=E("div","result-text","Référence originale · la prévisualisation compilée montre le rendu PPU réel (tuiles/palette/attributs NES)");
 let view=panel("PARTIE 1 — Aperçu NES (ce que la console affichera)",box);
 let refresh=()=>{if(seq!==viewSeq)return;canvas.width=camera?256:width;canvas.height=height;ctx.imageSmoothingEnabled=false;let x=camera?scroll:0;let image=(id==="map"&&qcLiveActive&&qcLiveCanvas&&!preview)?qcLiveCanvas:(preview||source);if(image)ctx.drawImage(image,x,0,canvas.width,height,0,0,canvas.width,height);
  if(overlay&&!preview)ctx.drawImage(overlay,x,0,canvas.width,height,0,0,canvas.width,height);
  if(showMask&&mask){let mc=E("canvas");mc.width=width;mc.height=height;let m=mc.getContext("2d");m.drawImage(mask,0,0);let im=m.getImageData(x,0,canvas.width,height);for(let i=0;i<im.data.length;i+=4){let a=im.data[i]===255?0:80;im.data[i]=185;im.data[i+1]=28;im.data[i+2]=46;im.data[i+3]=a}let t=E("canvas");t.width=canvas.width;t.height=height;t.getContext("2d").putImageData(im,0,0);ctx.drawImage(t,0,0)}
  if(grid){ctx.strokeStyle="#78e8e8aa";ctx.lineWidth=.35;for(let k=-(x%8);k<canvas.width;k+=8){ctx.beginPath();ctx.moveTo(k,0);ctx.lineTo(k,height);ctx.stroke()}for(let y=0;y<height;y+=8){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(canvas.width,y);ctx.stroke()}}
  if(attrGrid){ctx.strokeStyle="#ffcc6688";ctx.lineWidth=.6;for(let k=-(x%16);k<canvas.width;k+=16){ctx.beginPath();ctx.moveTo(k,0);ctx.lineTo(k,height);ctx.stroke()}for(let y=0;y<height;y+=16){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(canvas.width,y);ctx.stroke()}}
  if(id==="map"&&mark&&!qcLiveActive){ctx.strokeStyle="#f9ffbf";ctx.lineWidth=.8;for(let pos of Object.values(cat.cursor_positions)){ctx.beginPath();ctx.arc(pos.x+4,pos.y+4,2.6,0,2*Math.PI);ctx.stroke()}}
  canvas.style.width = nes1x ? (canvas.width+"px") : "";
  canvas.style.height = nes1x ? (canvas.height+"px") : "";
 };
 let mark=false,attrGrid=false,nes1x=false;
 let vt=add(E("div","view-tools"),checkbox("Masque protégé",false,v=>{showMask=v;refresh()}),checkbox("Grille 8×8",false,v=>{grid=v;refresh()}),checkbox("Attributs 16×16 (PPU)",false,v=>{attrGrid=v;refresh()}),checkbox("NES 1:1",false,v=>{nes1x=v;refresh()}));
 if(kind==="stage"){let r=E("input");r.type="range";r.min=0;r.max=136;r.value=72;r.disabled=true;r.oninput=()=>{scroll=+r.value;refresh()};vt.append(checkbox("Caméra",false,v=>{camera=v;scroll=+r.value;r.disabled=!v;refresh()}),r)}
 if(id==="map")vt.append(checkbox("Repères des 50 villes",false,v=>{mark=v;refresh()}));
 view.append(vt,out);
 let comparison=E("div","panorama-comparison"),emuProof=E("div","panorama-comparison");comparison.hidden=true;emuProof.hidden=true;view.append(comparison,emuProof);
 function invalidate(){optimizationBox.hidden=true;preview=null;overlay=null;comparison.hidden=true;emuProof.hidden=true;out.textContent="Projet modifié · relancer la validation";refresh()}
 function renderComparison(target,actual,m){
  comparison.hidden=false;comparison.replaceChildren(E("h3","","Comparaison à la même échelle · 392 × 240"));
  let left=E("canvas"),right=E("canvas"),heat=E("canvas");
  for(let [c,im] of [[left,target],[right,actual]]){c.width=392;c.height=240;let cx=c.getContext("2d");cx.imageSmoothingEnabled=false;cx.drawImage(im,0,0,392,240,0,0,392,240)}
  heat.width=392;heat.height=240;let hc=heat.getContext("2d"),a=left.getContext("2d").getImageData(0,0,392,240).data,b=right.getContext("2d").getImageData(0,0,392,240).data,h=hc.createImageData(392,240);
  for(let i=0;i<a.length;i+=4){let v=Math.round(Math.sqrt(((a[i]-b[i])**2+(a[i+1]-b[i+1])**2+(a[i+2]-b[i+2])**2)/3));h.data[i]=Math.min(255,v*2);h.data[i+1]=Math.max(0,100-v);h.data[i+2]=Math.max(0,45-v);h.data[i+3]=255}hc.putImageData(h,0,0);
  const figure=(label,c)=>add(E("div","panorama-figure"),E("b","",label),c);
  comparison.append(add(E("div","panorama-grid"),figure("Image cible recadrée",left),figure("ROM compilée",right)),
   add(E("div","toolbar"),E("span","pill","Erreur RVB zone éditable : "+m.rmse_editable+" / 255"),E("span","pill","Avant : "+m.rmse_original_editable),E("span","pill",m.changed_chr_tiles+" tuiles CHR modifiées"),E("span","pill",m.rle_optimized_segments+" segments RLE optimisés")),
   E("p","hint",(m.mmc3_split?"Moteur MMC3 4-Bandes actif (3 IRQ HBlank y=48/72/96, 256 Kio CHR TLROM, 508 tuiles uniques/terrain, RLE sans perte, "+(m.animate_crowd?"public personnalisé non-répétitif animé par flip de banque CHR":"public personnalisé fixe")+", compatible NES réelle). ":m.runtime_rewritten_tiles+" tuiles décoratives sont réécrites pendant le match. "+(m.high_fidelity?"Le public possède ses propres motifs, et le boîtier est restauré après chaque point.":m.preserve_animated?"Leur animation est préservée.":"Le rendu statique peut changer en jeu : utiliser la validation FCEUX."))),
   ...(m.attribute_fallbacks?[E("p","hint","Attributs de palette conservés dans "+m.attribute_fallbacks+" zone(s) pour respecter la mémoire de la ROM.")]:[]),
   E("p","hint","Erreur quadratique moyenne par canal (plus bas = mieux). Zone remappable : "+m.editable_area_pct+" % de la scène. L’erreur globale inclut les zones protégées : "+m.rmse_full+" / 255 (avant "+m.rmse_original_full+"). Ne constitue pas une note de ressemblance."),
   figure("Carte des différences RVB · rouge = erreur élevée",heat));
 }

 if(s.contexts?.length>1){view.append(field("Contexte",select(s.contexts.map(c=>[c.id,c.id.replace("p2_stage_","Circuit ").replace("p3_state_probe_states","Sélection des régions (Québec)")]),context,async v=>{context=v;preview=null;try{const r=await api("/api/rom/preview",{kind,id,context:v});source=await img(r.image);out.textContent=r.is_original?"État actuel : ROM originale.":"État actuel : ROM modifiée chargée ("+(r.name||"")+")";}catch(err){source=await img("/api/resource/screen/"+id+"/context-"+v);}refresh()})))}
 Promise.all([img(refURL),img(maskURL)]).then(async([a,b])=>{mask=b;
  // Show actual loaded ROM state by default (modified ROM or original).
  try{
    const r=await api("/api/rom/preview",{kind,id,context});
    source=await img(r.image);
    out.textContent = r.is_original ? "État actuel : ROM originale." : "État actuel : ROM modifiée chargée ("+(r.name||"")+") — valeurs réelles affichées.";
  }catch(e){
    source=a; // fallback to original ref
  }
  refresh();
 }).catch(e=>status(e.message,"error"));
 let side=E("div"),controls=panel("PARTIE 2 — Modifier le décor");
 if(kind==="stage"&&s.name_editable)controls.append(field("Nom du lieu",input(cur.name??s.name,v=>set(key,id,"name",v.toUpperCase()),11)));
 if(kind==="stage"&&!s.name_editable)controls.append(E("p","hint","Pas de nom de lieu autonome. Renommer l'adversaire dans Équipes."));
 let mode=select([["full_nametable","Image → tuiles et nametable"],["tile_swap","Remplacement de tuiles"],...(kind==="stage"?[["panorama","Optimisation de panorama"]]:[])],cur.mode||(image_kind==="panorama"?"panorama":"full_nametable"),v=>{
  if(v==="panorama"&&kind==="stage")format.value="panorama";
  else if(format.value==="panorama"||(format.value==="sheet"&&v!=="tile_swap"))format.value="photo";
  edit(p=>{p[key][id]??={};Object.assign(p[key][id],{mode:v,image_kind:format.value})});updateOptions();invalidate()
 });
 let format=select([...(kind==="stage"?[["panorama","Panorama complet · optimisation NES"]]:[]),["photo","Image à recadrer automatiquement"],["overlay","Calque NES transparent (dimensions exactes)"],["sheet","Planche de tuiles 128×128"]],image_kind,v=>{
  image_kind=v;mode.value=v==="sheet"?"tile_swap":v==="panorama"?"panorama":"full_nametable";
  edit(p=>{p[key][id]??={};Object.assign(p[key][id],{image_kind:v,mode:mode.value})});updateOptions();invalidate()
 });
 let detail=select([["1","Original (détail maximal)"],["2","Diviser le détail par 2"],["4","Diviser le détail par 4"],["8","Diviser le détail par 8 (style mosaïque)"]],String(cur.detail||1),v=>set(key,id,"detail",+v));
 // Simplifié: options techniques cachées, réglages "au mieux" par défaut.
 let advanced=E("details"); let advSum=E("summary","","Options avancées (facultatif)"); advanced.append(advSum);
 advanced.append(field("Mode",mode),field("Type d’image",format));
 let legacyOptions=E("div");legacyOptions.append(field("Simplification (image recadrée)",detail));advanced.append(legacyOptions);
 controls.append(E("p","hint","Importe une image : la conversion NES est automatique (meilleur rendu)."));
 controls.append(advanced);
 let po={trim:true,auto_palette:true,expanded:!!s.mmc3_supported,resampling:s.mmc3_supported?"crisp":"pixel",placement:"scene",optimization_goal:s.mmc3_supported?"scenery":"balanced",preserve_animated:!s.mmc3_supported,high_fidelity:!!s.mmc3_supported,mmc3_split:!!s.mmc3_supported,animate_crowd:true,fidelity_palette:"auto_smart",casing_art:true,crowd_color:true,crowd_detail:true,crop:[0,0,0,0],...(cur.panorama_options||{})};
 let panoramaOptions=E("div","panorama-options");
 let autoOnImport=checkbox("Optimiser automatiquement après import",autoOptimizeImport,v=>autoOptimizeImport=v);
 let optimizationBox=E("div","panorama-options");optimizationBox.hidden=true;
 function opt(k,v){if(v===undefined)delete po[k];else po[k]=v;set(key,id,"panorama_options",clone(po));invalidate();if(k==="mmc3_split"){render();return}if(k==="expanded"||k==="preserve_animated"||k==="high_fidelity"||k==="placement")updateOptions()}
 panoramaOptions.append(
  field("Placement de l’image",select([["scene","Vue complète (392 × 240)"],["backdrop","Paysage au-dessus des gradins (392 × 72)"]],po.placement,v=>opt("placement",v))),
  field("Priorité de conversion",select([["balanced","Équilibre du décor"],["scenery","Détails au-dessus des gradins"]],po.optimization_goal,v=>opt("optimization_goal",v))),
  E("p","hint","Choisis Vue complète pour une image de tout le stade. Paysage recadre au centre et remplace seulement l’arrière-plan au-dessus du public."),
  autoOnImport,
  checkbox("Retirer automatiquement le cadre noir",po.trim,v=>opt("trim",v)),
  checkbox("Optimiser les couleurs NES autorisées",po.auto_palette,v=>opt("auto_palette",v)),checkbox("Conserver les tuiles réécrites pendant le match (public animé)",po.preserve_animated,v=>{if(v&&po.high_fidelity){po.high_fidelity=false;fidelityCheck.children[0].checked=false}opt("preserve_animated",v)}),field("Rééchantillonnage",select([["pixel","Pixel art net"],["area","Moyenne de surface (pixel art détaillé)"],["hybrid","Mixte · paysage net / public lissé"],["smooth","Photo / illustration lissée"],["crisp","Contours adaptatifs"]],po.resampling,v=>opt("resampling",v))));
 let fidelityCheck=null,fidelityOptions=E("div","panorama-options");
 if(s.panorama_expanded||s.mmc3_supported){
  let box=checkbox("Accorder le boîtier du pointage au décor ("+s.name+")",po.expanded,v=>{if(!v&&po.high_fidelity){po.high_fidelity=false;fidelityCheck.children[0].checked=false}opt("expanded",v)});
  fidelityCheck=checkbox("Haute fidélité · banques privées et restauration après chaque point",po.high_fidelity,v=>{
    po.high_fidelity=v;
    if(v){po.expanded=true;po.preserve_animated=false;if(s.mmc3_supported&&!s.panorama_expanded)po.mmc3_split=true;box.children[0].checked=true;let preserved=[...panoramaOptions.children].find(n=>n.textContent.includes("Conserver les tuiles réécrites"));if(preserved)preserved.children[0].checked=false}
    set(key,id,"panorama_options",clone(po));invalidate();updateOptions();
  });
  fidelityOptions.append(E("p","hint","Moteur MMC3 4-Bandes (compatible vraie NES TLROM 256 Kio CHR) : 3 IRQ HBlank (y=48, 72, 96) allouent 508 tuiles uniques dédiées par terrain (ciel, décor, public, bannière + gradins latéraux) sans perte RLE, pour jusqu'à 8 terrains simultanés. Les chiffres et la mécanique restent intacts."),
   checkbox("Moteur MMC3 4-Bandes · 3 IRQ HBlank + 256 Kio CHR + public animé (NES réelle)",po.mmc3_split===true,v=>opt("mmc3_split",v)),
   checkbox("Animer le public personnalisé en match (flip de banque CHR Band 2)",po.animate_crowd!==false,v=>opt("animate_crowd",v)),
   field("Palette haute fidélité",select([["auto_smart","Automatique intelligente (recommandé)"],["stadium_metal","Stade · acier, briques & feuillage"],["stadium_indigo","Stade · indigo profond et brique"],["stadium_purple","Stade · mauve vif et brique"],["scenery","Paysage · deux verts et brique"],["scenery_dark","Paysage · ombre verte"],["scenery_brown","Paysage · brique sombre"],["scenery_lime","Paysage · vert clair"],["scenery_jade","Paysage · jade"],["garden","Jardin · vert et briques brunes"],["bright","Jardin · vert vif"],["architecture","Architecture · briques contrastées"],["warm","Couleurs chaudes"],["earth","Terre et briques"],["forest","Forêt"],["copper","Cuivre"],["leaf","Feuillage"],["moss","Mousse"],["auto","Recherche automatique"],["chromatic","Recherche automatique chromatique"]],po.fidelity_palette,v=>opt("fidelity_palette",v))),
   field("Priorité du paysage",select([["0","Équilibrée"],["1","Renforcée"],["2","Haute"],["3","Maximum"]],String(po.scenery_priority||0),v=>opt("scenery_priority",Number(v)))),
   field("Contraste des petits motifs",select([["0","Original"],["1","Renforcé"],["2","Fort"]],String(po.scenery_sharp||0),v=>opt("scenery_sharp",Number(v)))),
   checkbox("Importer les logos des deux panneaux du boîtier",po.casing_art,v=>opt("casing_art",v)),checkbox("Optimiser les couleurs du public",po.crowd_color,v=>opt("crowd_color",v)),checkbox("Détailler les tuiles du public non réécrites",po.crowd_detail,v=>opt("crowd_detail",v)),field("Motifs du public",select([["strip","Bande cohérente"],["coherent","Recherche multisource"]],po.crowd_strategy||"strip",v=>opt("crowd_strategy",v))),field("Raffinement du public",select([["0","Aucun"],["1","Conservateur"],["2","Équilibré"],["3","Intensif"]],String(po.crowd_refine||0),v=>opt("crowd_refine",Number(v)))));
  panoramaOptions.append(box,fidelityCheck,fidelityOptions)
 }
 let cropFields=E("div","quad");for(let [i,n] of ["Gauche %","Haut %","Droite %","Bas %"].entries()){let el=input(po.crop[i],v=>{let a=[...po.crop];a[i]=Math.min(25,Math.max(0,Number(v)||0));el.value=a[i];opt("crop",a)});el.type="number";el.min=0;el.max=25;el.step=.5;cropFields.append(field(n,el))}panoramaOptions.append(field("Affiner les tuiles après compression",select([["none","Non"],["medoid","Motifs sources"],["pixel","Pixels ajustés"]],po.tile_refine||"none",v=>opt("tile_refine",v))),field("Passes de réoptimisation RLE",select([["0","Aucune"],["1","Une passe"],["2","Deux passes"]],String(po.layout_refine||0),v=>opt("layout_refine",Number(v)))),checkbox("Verrouiller les attributs d’origine",po.lock_attributes===true,v=>opt("lock_attributes",v)),E("div","label","Marges à supprimer"),cropFields);controls.append(panoramaOptions);
 function updateOptions(){let yes=format.value==="panorama";panoramaOptions.hidden=!yes;fidelityOptions.hidden=!yes||!po.high_fidelity||po.placement==="backdrop";legacyOptions.hidden=yes||format.value==="sheet";maskURL="/api/resource/"+kind+"/"+id+"/"+(yes?(po.placement==="backdrop"?"panorama-mask-backdrop":po.high_fidelity?"panorama-mask-fidelity":"panorama-mask"+(po.expanded?"-expanded":"")+(po.preserve_animated?"-stable":"")):"mask");img(maskURL).then(m=>{mask=m;refresh()}).catch(()=>{});}
 let reg=cur.region|| (kind==="stage"?[0,0,392,112]:s.rect.map(k=>k*8)),ri=[];
 let qr=E("div","quad");for(let [i,n] of ["X","Y","L","H"].entries()){let inp=input(reg[i],v=>{reg[i]=+v;set(key,id,"region",[...reg])});inp.type="number";inp.step=8;inp.min=0;qr.append(field(n,inp));ri.push(inp)}legacyOptions.append(E("div","label","Région de l’image (pixels, multiples de 8)"),qr);
 let file=E("input");file.type="file";file.accept="image/png,image/jpeg,image/webp";let drop=add(E("div","drop"),E("b","","Importer ou déposer une image"),file,E("small","hint",cur.image?"Image présente dans le projet":"Aucune image importée"));
 async function imported(f){if(!f)return;try{let data=await fileURL(f);if(seq!==viewSeq)return;edit(p=>{p[key][id]??={};Object.assign(p[key][id],{image:data,image_kind:format.value,mode:format.value==="sheet"?"tile_swap":format.value==="panorama"?"panorama":mode.value,region:[...reg],detail:+detail.value,panorama_options:clone(po)})});drop.lastChild.textContent=f.name;invalidate();status("Image chargée. Optimiser et comparer pour vérifier le rendu.","ok");if(kind==="stage"&&format.value==="panorama"&&autoOnImport.children[0].checked)await optimizeImage()}catch(e){status(e.message,"error")}}
 file.onchange=()=>imported(file.files[0]);drop.ondragover=e=>{e.preventDefault();drop.classList.add("drag")};drop.ondragleave=()=>drop.classList.remove("drag");drop.ondrop=e=>{e.preventDefault();drop.classList.remove("drag");imported(e.dataTransfer.files[0])};
 controls.append(drop,add(E("div","toolbar"),btn("Modèle PNG",()=>{let a=E("a");a.href="/api/resource/"+kind+"/"+id+"/template";a.download=id+"_modele.png";a.click()}),btn("Planche CHR",()=>{let a=E("a");a.href="/api/resource/"+kind+"/"+id+"/sheet";a.download=id+"_chr.png";a.click()}),btn("Retirer image",()=>{edit(p=>{if(p[key][id])delete p[key][id].image});invalidate();drop.lastChild.textContent="Aucune image importée"})));
 let paint=btn("Commencer un dessin 8×8",async()=>{if(project[key][id]?.image&&project[key][id]?.image_kind!=="overlay"&&!confirm("Remplacer l'image importée par un dessin transparent ?"))return;
  let oc=E("canvas");oc.width=width;oc.height=height;
  if(project[key][id]?.image_kind==="overlay"&&project[key][id]?.image)try{oc.getContext("2d").drawImage(await img(project[key][id].image),0,0)}catch{}
  overlay=oc;drawMode=true;preview=null;paint.textContent="Dessin actif : cliquer sur une tuile";grid=true;refresh();
  edit(p=>{p[key][id]??={};Object.assign(p[key][id],{mode:"full_nametable",image_kind:"overlay",image:oc.toDataURL()})});mode.value="full_nametable";format.value="overlay";updateOptions();comparison.hidden=true;
 });
 let bs=select(cat.palette.map((p,i)=>[String(i),"Couleur "+i.toString(16).toUpperCase().padStart(2,"0")]),String(brush),v=>brush=+v);
 controls.append(add(E("div","toolbar"),paint,checkbox("Gomme",false,v=>erase=v)),field("Couleur du pinceau",bs));
 canvas.onpointerdown=e=>{if(!drawMode||!overlay)return;let r=canvas.getBoundingClientRect(),x=Math.floor(((e.clientX-r.left)*canvas.width/r.width+(camera?scroll:0))/8)*8,y=Math.floor((e.clientY-r.top)*height/r.height/8)*8;
  let safe=kind==="stage"?s.cells.some(k=>k[0]===x/8&&k[1]===y/8):x/8>=s.rect[0]&&x/8<s.rect[0]+s.rect[2]&&y/8>=s.rect[1]&&y/8<s.rect[1]+s.rect[3];if(!safe){status("Cellule protégée","warn");return}
  let c=overlay.getContext("2d");if(erase)c.clearRect(x,y,8,8);else{c.fillStyle="rgb("+cat.palette[brush].join(",")+")";c.fillRect(x,y,8,8)}set(key,id,"image",overlay.toDataURL());preview=null;refresh()
 };
 async function optimizeImage(){
  if(busy){status("Une conversion ou compilation est déjà en cours…","warn");return}
  if(!project[key][id]?.image||format.value!=="panorama"){status("Importer d’abord une image en mode panorama.","warn");return}
  busy=true;let rev=revision;maxButton.disabled=true;pv.disabled=true;out.textContent="Recherche des meilleures conversions NES…";status("Comparaison des palettes, des motifs et des compressions…");
  try{
   let r=await api("/api/stage-optimize",{project,id});
   if(seq!==viewSeq||rev!==revision)return;
   edit(p=>{p[key][id].panorama_options=clone(r.options)});
   optimizedPreview={id,revision,result:r};
   render();
   status("Décor remplacé · "+r.optimization.tested+" conversions valides comparées.","ok");
  }catch(e){out.textContent=e.message;out.className="result-text error";status("Optimisation refusée — "+e.message,"error")}
  finally{busy=false;maxButton.disabled=false;pv.disabled=false}
 }
 let maxButton=btn("✨ Auto-convertir l'image en décor NES (qualité max)",optimizeImage,"primary");
 if(kind==="stage")panoramaOptions.append(maxButton,optimizationBox);
 let pv=btn("✅ Mettre à jour l'aperçu NES",async()=>{if(busy){status("Une conversion ou compilation est déjà en cours…","warn");return}busy=true;let rev=revision;pv.disabled=true;maxButton.disabled=true;out.textContent="Conversion et validation RLE…";out.className="result-text";try{let r=await api("/api/preview",{project,kind,id,context});if(seq===viewSeq&&rev===revision){preview=await img(r.image);drawMode=false;refresh();out.textContent="Aperçu NES à jour · "+r.report.total_bytes_changed+" octets modifiés";out.className="result-text ok";
 if(r.target&&r.report.panoramas?.[id])renderComparison(await img(r.target),preview,r.report.panoramas[id]);else comparison.hidden=true;
 status("Aperçu NES mis à jour ("+r.report.total_bytes_changed+" octets modifiés)","ok")}}catch(e){out.textContent=e.message;out.className="result-text error";status("Import refusé — "+e.message,"error")}finally{busy=false;pv.disabled=false;maxButton.disabled=false}},"primary");
 controls.append(pv,E("p","hint","La conversion conserve la taille RLE, les palettes autorisées et la géométrie protégée. Une image complexe peut être refusée en mode classique; le panorama ajuste automatiquement les motifs."));
 if(kind==="stage"){
  let ev=btn("🎮 Tester dans l'émulateur FCEUX",async()=>{if(busy)return;busy=true;let rev=revision;ev.disabled=true;emuProof.hidden=false;emuProof.replaceChildren(E("p","","Compilation et match automatisé dans FCEUX…"));
   try{let r=await api("/api/stage-emulator",{project,id});
    if(seq!==viewSeq||rev!==revision)return;
    let g=E("div","panorama-grid");for(let [k,label] of [["initial","Début"],["gameplay","En jeu"],["late","Après 20 secondes"]]){let image=E("img");image.src=r.captures[k];image.alt=label+" : image capturée dans FCEUX";g.append(add(E("div","panorama-figure"),E("b","",label),image))}
    emuProof.replaceChildren(E("h3","","Validation FCEUX · 3 captures réelles"),g,E("p","ok","Score réel : "+r.score.join(" – ")),E("p","hint",(r.stage_fixture?"Sélection du terrain accélérée en RAM par un test, aucun changement du score. ":"")+"ROM : "+r.sha256));
   }catch(e){emuProof.replaceChildren(E("p","error",e.message))}finally{busy=false;ev.disabled=false}
  });controls.append(ev)
 }
 side.append(controls);updateOptions();
 if(kind==="stage"){
  if(s.mmc3_supported&&(po.mmc3_split||s.mmc3_active)){
   let basePal=po.custom_palette||cur.palette||s.palette;
   let all16=Array.from({length:16},(_,i)=>i);
   let resetPal=btn("Revenir en palette automatique",()=>{delete po.custom_palette;opt("custom_palette",undefined);render()});
   resetPal.disabled=!po.custom_palette;
   side.append(panel("PARTIE 4 — Palette NES (16 couleurs · ROM actuelle)",makePalette([...basePal],all16,x=>{x[4]=x[8]=x[12]=x[0];if(project[key][id]?.image){po.custom_palette=x;opt("custom_palette",x)}else{set(key,id,"palette",x);invalidate()}}),add(E("div","toolbar"),resetPal),E("p","hint","Toutes les 16 couleurs NES de la ROM active (ciel, sable du terrain, boîtier, cadre, bannières) sont affichées et modifiables en mode MMC3. Les indices 0/4/8/12 partagent la couleur de fond universelle 2C02.")));
  }else{
   side.append(panel("PARTIE 4 — Palette NES du terrain (ROM actuelle)",makePalette([...(cur.palette||s.palette)],s.palette_editable,x=>set(key,id,"palette",x)),E("p","hint",s.mmc3_supported?"Active le moteur MMC3 dans les options Haute fidélité pour déverrouiller les 16 couleurs du terrain.":(s.dynamic?"Palette animée verrouillée.":"En mode panorama classique, le moteur sélectionne les couleurs autorisées."))));
  }
 }
 else{for(let p of s.palettes){let arr=(cur.palettes?.[p.prg_offset_hex]||p.current_hex||p.original_hex).match(/../g);side.append(panel("Palette de l'écran (ROM actuelle)",makePalette(arr,p.editable_indices,a=>edit(pr=>{pr[key][id]??={};pr[key][id].palettes??={};pr[key][id].palettes[p.prg_offset_hex]=a.join("")}))))}}
  if(kind=="stage"){
   let deco=E("div"); let decoBtn=btn("Décomposer le décor (nametable/palette/banques)",async()=>{try{decoBtn.disabled=true;let d=await api("/api/decor/decompose/"+id); deco.replaceChildren(E("pre","summary-lines",JSON.stringify({stage:d.stage,name:d.name,banks:d.banks,palette:d.palette,editable_indices:d.editable_indices,editable_cells:d.editable_cells.length,streams:d.streams},null,2))); status("Décor décomposé.","ok");}catch(e){status(e.message,"error")}finally{decoBtn.disabled=false}});
   side.append(panel("PARTIE 3 — Décomposer le décor (détails techniques)",add(E("div","toolbar"),decoBtn,btn("Exporter JSON",async()=>{let d=await api("/api/decor/decompose/"+id);download(id+"_decompose.json",new Blob([JSON.stringify(d,null,2)],{type:"application/json"}));})),deco,E("p","hint","Affiche les banques CHR BG, la palette, les cellules/streams RLE (CPU/PPU) du décor. Utile pour modifier précisément chaque élément.")));
  }
  const hasEdits = !!(project[key] && project[key][id] && Object.keys(project[key][id]).length>0);
  const hasFreshOpt = kind==="stage" && optimizedPreview?.id===id && optimizedPreview.revision===revision;
  if(hasEdits && !preview && !hasFreshOpt){ out.textContent="Modifications trouvées dans le projet — affichage du rendu NES réel..."; setTimeout(()=>{ if(!busy && seq===viewSeq) pv.click(); }, 60); }
 main.append(add(E("div","layout"),view,side));
 if(kind==="stage"&&optimizedPreview?.id===id&&optimizedPreview.revision===revision){
  const r=optimizedPreview.result,o=r.optimization;
  Promise.all([img(r.image),img(r.target)]).then(([a,b])=>{
   if(seq!==viewSeq||optimizedPreview?.revision!==revision)return;
   preview=a;drawMode=false;refresh();renderComparison(b,a,r.report.panoramas[id]);
   out.textContent="Meilleur candidat compilé · "+r.report.total_bytes_changed+" octets modifiés";out.className="result-text ok";
   optimizationBox.hidden=false;optimizationBox.replaceChildren(E("b","","Optimisation automatique terminée"),
    E("p","ok",o.tested+" candidates valides · "+o.rejected+" refusées par les garde-fous"),
    E("p","", "Score comparatif : "+o.winner.score+(o.incumbent?" (avant : "+o.incumbent.score+")":"")),
    ...(o.winner.rmse_scenery!==null?[E("p","hint","Erreur RVB au-dessus du public : "+o.winner.rmse_scenery+" / 255. Détails hors fond uniforme : "+(o.winner.rmse_scenery_foreground??"—")+".")]:[]),
    E("p","hint",o.metric+". Erreur RVB scène, cible commune : "+o.winner.rmse_full+" / 255. Le résultat reste limité par la NES."),
    E("p","hint","Paramètres gagnants enregistrés dans le projet. Tester le match avant export."));
  }).catch(e=>status(e.message,"error"))
 }
}
let currentBank=0,currentTile=0,paintIndex=1,rawOriginal=[];
async function chrPage(){
 let seq=viewSeq;
 let totalBanks=cat.chr_bank_count||128;
 if(currentBank>=totalBanks)currentBank=0;
 main.append(title("Graphiques CHR — mode expert","Accès aux "+(totalBanks*64).toLocaleString("fr-FR")+" tuiles de la ROM chargée ("+cat.rom_name+"). Les banques 0–127 sont éditables en mode expert; les banques 128–255 affichent les décors MMC3 4-Bandes de la ROM."));
 let expert=checkbox("J'assume les effets sur les ressources partagées et les éléments protégés",project.expert,v=>edit(p=>p.expert=v,true));main.append(panel("Accès avancé",E("p","warn","Ce mode peut modifier des sprites, polices, logos, titres, HUD, filet ou terrain. Les visuels ne sont pas garantis sans effet de bord. Utiliser les ateliers sûrs pour les ressources cartographiées."),expert));
 let choose=select(Array.from({length:totalBanks},(_,i)=>[String(i),"Banque "+i.toString(16).toUpperCase().padStart(2,"0")+" · "+i+(i>=128?" (MMC3)":"")]),String(currentBank),v=>{currentBank=+v;currentTile=0;render()});
 main.append(field("Banque CHR de 1 Kio ("+totalBanks+" banques dans "+cat.rom_name+")",choose),E("p","hint",(cat.bank_usage[String(currentBank)]||[]).join(" · ")||"Usage non cartographié dans les traces; édition expert uniquement."));
 let bank=E("canvas"),pixel=E("canvas");bank.width=64;bank.height=64;pixel.width=8;pixel.height=8;
 let sw=E("div","swatches"),gray=[0,85,170,255],lbl=E("div","label"),file=E("input");file.type="file";file.accept="image/png,image/jpeg,image/webp";file.disabled=!project.expert;
 let raw=await api("/api/resource/chr/"+currentBank+"/tiles");if(seq!==viewSeq)return;rawOriginal=raw.tiles;
 const tile=t=>project.chr[String(currentBank*64+t)]||rawOriginal[t];
 function refresh(){
  let bc=bank.getContext("2d"),pc=pixel.getContext("2d");
  for(let t=0;t<64;t++){let px=tile(t);for(let i=0;i<64;i++){let c=gray[px[i]];bc.fillStyle="rgb("+[c,c,c].join(",")+")";bc.fillRect(t%8*8+i%8,Math.floor(t/8)*8+(i>>3),1,1)}}
  bc.strokeStyle="#b9f86a";bc.lineWidth=.4;bc.strokeRect(currentTile%8*8+.2,Math.floor(currentTile/8)*8+.2,7.6,7.6);
  for(let i=0;i<64;i++){let c=gray[tile(currentTile)[i]];pc.fillStyle="rgb("+[c,c,c].join(",")+")";pc.fillRect(i%8,i>>3,1,1)}
  lbl.textContent="Tuile "+currentTile.toString(16).toUpperCase().padStart(2,"0")+" · index global "+(currentBank*64+currentTile);
 }
 for(let i=0;i<4;i++){let b=btn(String(i),()=>{paintIndex=i;for(let ch of sw.children)ch.classList.toggle("chosen",+ch.textContent===i)},i===paintIndex?"chosen":"");b.style.backgroundColor="rgb("+[gray[i],gray[i],gray[i]].join(",")+")";b.style.color=i<2?"white":"black";sw.append(b)}
 bank.onpointerdown=e=>{let r=bank.getBoundingClientRect();currentTile=Math.min(63,Math.floor((e.clientY-r.top)*8/r.height)*8+Math.floor((e.clientX-r.left)*8/r.width));refresh()};
 function draw(e){if(!project.expert)return;let r=pixel.getBoundingClientRect(),x=Math.floor((e.clientX-r.left)*8/r.width),y=Math.floor((e.clientY-r.top)*8/r.height);if(x<0||x>7||y<0||y>7)return;let t=Array.from(tile(currentTile));t[y*8+x]=paintIndex;if(t.every((v,i)=>v===rawOriginal[currentTile][i]))edit(p=>delete p.chr[String(currentBank*64+currentTile)]);else edit(p=>p.chr[String(currentBank*64+currentTile)]=t);refresh()}
 pixel.onpointerdown=e=>{pixel.setPointerCapture(e.pointerId);draw(e)};pixel.onpointermove=e=>{if(e.buttons===1)draw(e)};
 file.onchange=async()=>{if(!file.files[0]||!project.expert)return;try{let im=await img(await fileURL(file.files[0])),can=E("canvas");can.width=64;can.height=64;let c=can.getContext("2d");c.drawImage(im,0,0,64,64);let a=c.getImageData(0,0,64,64).data;edit(p=>{for(let t=0;t<64;t++){let px=[];for(let i=0;i<64;i++){let off=((Math.floor(t/8)*8+(i>>3))*64+t%8*8+i%8)*4;px.push(Math.round((a[off]*.299+a[off+1]*.587+a[off+2]*.114)/85))}let key=String(currentBank*64+t);if(px.every((v,i)=>v===rawOriginal[t][i]))delete p.chr[key];else p.chr[key]=px}});refresh()}catch(e){status(e.message,"error")}};
 let restore=btn("Restaurer cette tuile",()=>{edit(p=>delete p.chr[String(currentBank*64+currentTile)]);refresh()});
 let restoreBank=btn("Restaurer banque",()=>{if(confirm("Annuler les éditions expert de cette banque ?")){edit(p=>{for(let t=0;t<64;t++)delete p.chr[String(currentBank*64+t)]});refresh()}});
 let save=btn("Exporter planche 64×64",()=>{let c=E("canvas");c.width=64;c.height=64;let g=c.getContext("2d");for(let t=0;t<64;t++)for(let i=0;i<64;i++){let n=gray[tile(t)[i]];g.fillStyle="rgb("+[n,n,n].join(",")+")";g.fillRect(t%8*8+i%8,Math.floor(t/8)*8+(i>>3),1,1)}c.toBlob(b=>download("bank_"+currentBank+".png",b))});
 main.append(panel("PARTIE 2 — Édition pixel par pixel (tuile sélectionnée)",add(E("div","tile-editor"),add(E("div"),E("h3","","Banque de 64 tuiles"),bank,add(E("div","toolbar"),save,restoreBank)),add(E("div"),lbl,pixel,sw,restore)),field("Importer une planche (quantification 4 niveaux)",file)));refresh()
}
let spriteCharIdx=0,spritePoseIdx=0,spriteColor=1,spritePal0=["0F","06","14","35"],spritePal1=["0F","06","27","35"],spriteGrid=false,spriteSheetBank=108,spriteSheetPal=["0F","03","37","26"],spriteSheetColor=1,spriteGenUndo=null;
async function spritesPage(){
  let seq=viewSeq;
  main.append(title("Sprites / Personnages — Atelier assemblé","Édite une seule pose d'un personnage puis génère automatiquement toutes ses animations (ou reviens en arrière en 1 clic). Toutes les poses utilisent leurs vraies banques CHR (match ou victoire) et les planches 2 Ko complètes sont éditables en dessous."));
  let meta=await api("/api/sprites/metasprites"); if(seq!==viewSeq) return;
  const rgbOf=hex=>cat.palette[parseInt(hex,16)&63]||[0,0,0];
  let curChar=meta.characters[spriteCharIdx]||meta.characters[0];
  spritePal0=[...curChar.pal0];
  spritePal1=[...curChar.pal1];
  let spritePal2=curChar.pal2?[...curChar.pal2]:null;
  let spritePal3=curChar.pal3?[...curChar.pal3]:null;
  const curPoses=()=>curChar.pose_set==="victory"?(meta.victory_poses||[]):(curChar.pose_set==="referee"?(meta.referee_poses||[]):meta.poses);
  let rawPairTiles=[];
  let sheetTiles=[];

  // Visual 64-color NES hardware palette popover picker (replaces buggy transparent <select>)
  let openColorPop=null;
  const closeColorPop=()=>{if(openColorPop){openColorPop.remove();openColorPop=null;}};
  function openNesColorPicker(anchorEl, currentHex, onPick){
    closeColorPop();
    const pop=E("div","nes-color-pop");
    const curVal=parseInt(currentHex,16)&63;
    for(let k=0;k<64;k++){
      const hex=k.toString(16).toUpperCase().padStart(2,"0");
      const c=cat.palette[k]||[0,0,0];
      const b=btn("",()=>{onPick(hex); closeColorPop();},k===curVal?"chosen":"");
      b.title="NES $"+hex+" · RGB("+c.join(",")+")";
      b.style.backgroundColor="rgb("+c.join(",")+")";
      pop.append(b);
    }
    document.body.append(pop);
    const r=anchorEl.getBoundingClientRect();
    const pw=pop.offsetWidth||410, ph=pop.offsetHeight||130;
    const left=Math.max(8,Math.min(window.innerWidth-pw-8,r.left));
    const top=(r.bottom+ph+10<window.innerHeight)?(r.bottom+6):Math.max(8,r.top-ph-6);
    pop.style.left=left+"px"; pop.style.top=top+"px";
    openColorPop=pop;
    const onDocDown=e=>{if(!pop.contains(e.target)&&!anchorEl.contains(e.target)){closeColorPop();document.removeEventListener("pointerdown",onDocDown);}};
    setTimeout(()=>document.addEventListener("pointerdown",onDocDown),0);
  }

  const getTile=(baseBank,rawArr,t)=>project.chr[String(baseBank*64+t)]||rawArr[t]||new Array(64).fill(0);

  // Render an assembled metasprite pose onto a canvas (size = pose.width x pose.height)
  function drawPose(canvas, pose, baseBank, rawArr, p0, p1, showGrid, checkerBg){
    const w=pose.width, h=pose.height;
    canvas.width=w; canvas.height=h;
    const ctx=canvas.getContext("2d");
    if(checkerBg){
      for(let y=0;y<h;y++) for(let x=0;x<w;x++){
        ctx.fillStyle=((x+y)%2===0)?"#151f29":"#0f171f";
        ctx.fillRect(x,y,1,1);
      }
    }else{
      ctx.fillStyle="#0d151d"; ctx.fillRect(0,0,w,h);
    }
    const pals=[p0.map(rgbOf), p1.map(rgbOf), (spritePal2||p0).map(rgbOf), (spritePal3||p1).map(rgbOf)];
    for(let k=pose.sprites.length-1;k>=0;k--){
      const sp=pose.sprites[k];
      const pix=getTile(baseBank,rawArr,sp.tile);
      const pal=pals[sp.pal&3];
      const sx=pose.ox+sp.dx, sy=pose.oy+sp.sy;
      for(let py=0;py<8;py++) for(let px=0;px<8;px++){
        const v=pix[(sp.vflip?7-py:py)*8+(sp.hflip?7-px:px)]&3;
        if(v===0) continue;
        const xx=sx+px, yy=sy+py;
        if(xx>=0&&xx<w&&yy>=0&&yy<h){
          ctx.fillStyle="rgb("+pal[v].join(",")+")";
          ctx.fillRect(xx,yy,1,1);
        }
      }
    }
    if(showGrid){
      ctx.strokeStyle="#74d8df66"; ctx.lineWidth=.35;
      for(const sp of pose.sprites){
        ctx.strokeRect(pose.ox+sp.dx+.15,pose.oy+sp.sy+.15,7.7,7.7);
      }
    }
  }

  // Map pixel (x,y) on the assembled pose -> topmost OAM sprite tile & local (tx,ty)
  function hitPose(pose, x, y){
    for(let k=0;k<pose.sprites.length;k++){
      const sp=pose.sprites[k];
      const lx=x-(pose.ox+sp.dx), ly=y-(pose.oy+sp.sy);
      if(lx>=0&&lx<8&&ly>=0&&ly<8){
        return {sp, tx:sp.hflip?7-lx:lx, ty:sp.vflip?7-ly:ly};
      }
    }
    return null;
  }

  // --- PARTIE 1 : PERSONNAGES ASSEMBLÉS (METASPRITES) ---
  const charSel=select(meta.characters.map((ch,i)=>[String(i),ch.name+" (Banques "+ch.bank+"+"+(ch.bank+1)+")"]),String(spriteCharIdx),async v=>{
    spriteCharIdx=+v; curChar=meta.characters[spriteCharIdx];
    spritePoseIdx=0;
    spritePal0=[...curChar.pal0]; spritePal1=[...curChar.pal1];
    spritePal2=curChar.pal2?[...curChar.pal2]:null;
    spritePal3=curChar.pal3?[...curChar.pal3]:null;
    rebuildPoseStrip();
    await loadCharPair();
  });
  const mainCanvas=E("canvas"), poseTitle=E("h3","",""), poseInfo=E("div","hint",""), poseStripLbl=E("div","label","");
  const pal0Bar=E("div","sprite-pal-bar"), pal1Bar=E("div","sprite-pal-bar"), swBox=E("div","swatches");
  const poseStrip=E("div","pose-strip");

  function rebuildPoseStrip(){
    const plist=curPoses();
    if(!plist.some(p=>p.id===spritePoseIdx)) spritePoseIdx=plist[0]?.id??0;
    poseStripLbl.textContent="Choisir une des "+plist.length+" poses assemblées ("+curChar.name+")";
    poseStrip.replaceChildren();
    for(const pose of plist){
      const cv=E("canvas");
      const b=add(E("button","pose-btn"), cv, E("small","",pose.name));
      b.type="button"; b.dataset.pid=String(pose.id);
      b.onclick=()=>{spritePoseIdx=pose.id; redrawCharacter();};
      poseStrip.append(b);
    }
  }

  function makePalRow(targetArr, container, labelPrefix, onChange){
    container.replaceChildren();
    for(let i=0;i<4;i++){
      const slot=E("button","sprite-pal-slot"); slot.type="button";
      const sw=E("span","sw"); sw.style.backgroundColor=i===0?"#151f29":"rgb("+rgbOf(targetArr[i]).join(",")+")";
      const hx=E("span","hex-lbl",i===0?"TRANS":"$"+targetArr[i]);
      slot.append(E("small","hint",i===0?"0":labelPrefix+i),sw,hx);
      if(i===0){slot.disabled=true; slot.title="Index 0 : toujours transparent sur NES";}
      else{
        slot.title="Cliquer pour choisir une couleur NES 2C02";
        slot.onclick=()=>openNesColorPicker(slot, targetArr[i], v=>{
          targetArr[i]=v;
          sw.style.backgroundColor="rgb("+rgbOf(v).join(",")+")";
          hx.textContent="$"+v;
          if(onChange) onChange();
        });
      }
      container.append(slot);
    }
  }
  function rebuildSwatches(){
    swBox.replaceChildren();
    const names=["0 · Gomme","1 · Contour","2 · Détail","3 · Peau"];
    for(let i=0;i<4;i++){
      const c1=rgbOf(spritePal1[i]), c0=rgbOf(spritePal0[i]);
      const chip=E("span","brush-chip");
      if(i===0){
        chip.style.background="repeating-conic-gradient(#334155 0% 25%, #0f172a 0% 50%) 50% / 10px 10px";
      }else{
        chip.style.background="linear-gradient(135deg, rgb("+c1.join(",")+") 50%, rgb("+c0.join(",")+") 50%)";
      }
      const b=add(E("button","brush-btn"+(i===spriteColor?" chosen":"")), chip, E("span","",names[i]));
      b.type="button"; b.dataset.idx=String(i);
      b.onclick=()=>{
        spriteColor=i;
        for(const ch of swBox.children) ch.classList.toggle("chosen",+ch.dataset.idx===i);
      };
      swBox.append(b);
    }
  }
  function redrawCharacter(){
    if(!rawPairTiles.length) return;
    const plist=curPoses();
    const pose=plist.find(p=>p.id===spritePoseIdx)||plist[0];
    if(!pose) return;
    spritePoseIdx=pose.id;
    poseTitle.textContent=curChar.name+" — "+pose.name+" ("+pose.width+"×"+pose.height+" px, "+pose.sprites.length+" tuiles)";
    drawPose(mainCanvas, pose, curChar.bank, rawPairTiles, spritePal0, spritePal1, spriteGrid, true);
    const edited=Array.from({length:128},(_,t)=>project.chr[String(curChar.bank*64+t)]?1:0).reduce((a,b)=>a+b,0);
    poseInfo.textContent=(edited?edited+" tuile(s) modifiée(s) sur ce personnage · ":"Aucune modification sur ce personnage · ")+"Modifie cette pose puis clique « ✨ Générer toutes les animations ».";
    undoGenBtn.disabled=!(spriteGenUndo && spriteGenUndo.bank===curChar.bank);
    for(const btnEl of poseStrip.children){
      const pid=+btnEl.dataset.pid;
      const pObj=plist.find(x=>x.id===pid);
      if(!pObj) continue;
      btnEl.classList.toggle("active",pid===spritePoseIdx);
      const cv=btnEl.querySelector("canvas");
      drawPose(cv, pObj, curChar.bank, rawPairTiles, spritePal0, spritePal1, false, false);
    }
  }
  async function loadCharPair(){
    const r=await api("/api/sprite/pair/"+curChar.bank+"/tiles");
    if(seq!==viewSeq) return;
    rawPairTiles=r.tiles;
    makePalRow(spritePal1, pal1Bar, "Peau ", ()=>{rebuildSwatches(); redrawCharacter();});
    makePalRow(spritePal0, pal0Bar, "Short ", ()=>{rebuildSwatches(); redrawCharacter();});
    rebuildSwatches();
    redrawCharacter();
  }
  function paintOnPose(e){
    const plist=curPoses();
    const pose=plist.find(p=>p.id===spritePoseIdx)||plist[0];
    const r=mainCanvas.getBoundingClientRect();
    const x=Math.floor((e.clientX-r.left)*pose.width/r.width);
    const y=Math.floor((e.clientY-r.top)*pose.height/r.height);
    const hit=hitPose(pose, x, y);
    if(!hit) return;
    const t=Array.from(getTile(curChar.bank, rawPairTiles, hit.sp.tile));
    const idx=hit.ty*8+hit.tx;
    if(t[idx]===spriteColor) return;
    t[idx]=spriteColor;
    const key=String(curChar.bank*64+hit.sp.tile);
    const same=t.every((v,i)=>v===rawPairTiles[hit.sp.tile][i]);
    edit(p=>{p.expert=true; if(same) delete p.chr[key]; else p.chr[key]=t;});
    redrawCharacter();
    if(spriteSheetBank===curChar.bank) redrawSheet();
    status("Personnage modifié ("+curChar.name+" · tuile $"+hit.sp.tile.toString(16).toUpperCase().padStart(2,"0")+") · clique « ✨ Générer toutes les animations » ou « ⬇ Compiler la ROM ».","ok");
  }
  mainCanvas.onpointerdown=e=>{mainCanvas.setPointerCapture(e.pointerId); paintOnPose(e);};
  mainCanvas.onpointermove=e=>{if(e.buttons===1) paintOnPose(e);};

  const genAllBtn=btn("✨ Générer toutes les animations depuis cette pose",async()=>{
    const plist=curPoses();
    const pose=plist.find(p=>p.id===spritePoseIdx)||plist[0];
    if(!pose||!rawPairTiles.length) return;
    genAllBtn.disabled=true;
    status("Génération automatique de toutes les animations depuis « "+pose.name+" »…");
    try{
      // Save exact snapshot of all 128 tiles BEFORE generation for 1-click Undo!
      const snap={};
      for(let t=0;t<128;t++){
        const k=String(curChar.bank*64+t);
        snap[k]=project.chr[k]?[...project.chr[k]]:null;
      }
      const curTiles=Array.from({length:128},(_,t)=>Array.from(getTile(curChar.bank,rawPairTiles,t)));
      const res=await api("/api/sprites/propagate",{bank:curChar.bank,source_pose_id:pose.id,pose_set:curChar.pose_set||"match",tiles:curTiles});
      if(seq!==viewSeq) return;
      spriteGenUndo={bank:curChar.bank,poseName:pose.name,snap};
      edit(p=>{
        p.expert=true;
        for(let t=0;t<128;t++){
          const k=String(curChar.bank*64+t);
          const arr=res.tiles[t];
          if(arr.every((v,i)=>v===rawPairTiles[t][i])) delete p.chr[k];
          else p.chr[k]=arr;
        }
      });
      redrawCharacter();
      if(spriteSheetBank===curChar.bank) redrawSheet();
      status("✨ "+res.poses_updated+" animation(s) générées depuis « "+pose.name+" » ("+res.updated_tiles+" tuiles mises à jour"+(res.head_transferred?" · tête/coiffe transférée":"")+"). Tu peux revenir en arrière en 1 clic.","ok");
    }catch(err){status(err.message,"error");}
    finally{genAllBtn.disabled=false; undoGenBtn.disabled=!(spriteGenUndo && spriteGenUndo.bank===curChar.bank);}
  },"primary");

  const undoGenBtn=btn("↶ Retour arrière (annuler génération)",()=>{
    if(!spriteGenUndo || spriteGenUndo.bank!==curChar.bank){status("Aucune génération récente à annuler sur ce personnage.","warn");return;}
    const {snap,poseName}=spriteGenUndo;
    spriteGenUndo=null;
    edit(p=>{
      for(const [k,val] of Object.entries(snap)){
        if(val===null) delete p.chr[k];
        else p.chr[k]=[...val];
      }
    });
    redrawCharacter();
    if(spriteSheetBank===curChar.bank) redrawSheet();
    status("↶ Retour arrière effectué : animations restaurées à l'état juste avant la génération depuis « "+poseName+" ».","ok");
  });
  undoGenBtn.disabled=!(spriteGenUndo && spriteGenUndo.bank===curChar.bank);

  const expPoseBtn=btn("Exporter pose PNG",()=>{
    const plist=curPoses();
    const pose=plist.find(p=>p.id===spritePoseIdx)||plist[0];
    const c=E("canvas"); drawPose(c, pose, curChar.bank, rawPairTiles, spritePal0, spritePal1, false, false);
    const ctx=c.getContext("2d"); const im=ctx.getImageData(0,0,c.width,c.height);
    for(let i=0;i<im.data.length;i+=4){ if(im.data[i]===13&&im.data[i+1]===21&&im.data[i+2]===29) im.data[i+3]=0; }
    ctx.putImageData(im,0,0);
    c.toBlob(b=>download(curChar.id+"_pose_"+String(pose.id).padStart(2,"0")+".png",b));
  });
  const impPoseInput=E("input"); impPoseInput.type="file"; impPoseInput.accept="image/png,image/jpeg,image/webp";
  let convRemoveBg=true, convBgTol=38, convFitMode="silhouette", convAutoProp=false;
  const convTolLbl=E("small","hint","Tolérance fond : 38");
  const convTolRng=E("input"); convTolRng.type="range"; convTolRng.min=12; convTolRng.max=95; convTolRng.value=38;
  convTolRng.oninput=()=>{convBgTol=+convTolRng.value; convTolLbl.textContent="Tolérance fond : "+convBgTol;};
  const convFitSel=select([
    ["silhouette","Ajuster à la silhouette du joueur"],
    ["contain","Centrer dans la pose (proportions conservées)"],
    ["stretch","Étirer sur tout le cadre de la pose"]
  ], convFitMode, v=>{convFitMode=v;});
  const convPoseBtn=btn("🖼️ Convertir l'image en sprite NES",async()=>{
    if(!impPoseInput.files[0]){status("Choisis d'abord une image PNG/JPEG/WebP.","warn");return;}
    convPoseBtn.disabled=true;
    status("Conversion intelligente de l'image en sprite NES 2C02…");
    try{
      const plist=curPoses();
      const pose=plist.find(p=>p.id===spritePoseIdx)||plist[0];
      const dataUrl=await fileURL(impPoseInput.files[0]);
      // Save undo snapshot before applying converted sprite
      const snap={};
      for(let t=0;t<128;t++){const k=String(curChar.bank*64+t); snap[k]=project.chr[k]?[...project.chr[k]]:null;}
      const curTiles=Array.from({length:128},(_,t)=>Array.from(getTile(curChar.bank,rawPairTiles,t)));
      const res=await api("/api/sprites/convert-image",{
        image:dataUrl, bank:curChar.bank, mode:"pose",
        pose_id:pose.id, pose_set:curChar.pose_set||"match",
        pal0:spritePal0, pal1:spritePal1, pal2:spritePal2, pal3:spritePal3, tiles:curTiles,
        remove_bg:convRemoveBg, bg_tolerance:convBgTol, fit_mode:convFitMode
      });
      if(seq!==viewSeq) return;
      let finalTiles=res.tiles;
      let extraMsg="";
      if(convAutoProp){
        const prop=await api("/api/sprites/propagate",{bank:curChar.bank,source_pose_id:pose.id,pose_set:curChar.pose_set||"match",tiles:finalTiles});
        if(seq!==viewSeq) return;
        finalTiles=prop.tiles;
        extraMsg=" + "+prop.poses_updated+" animations générées";
      }
      spriteGenUndo={bank:curChar.bank,poseName:"Import image ("+pose.name+")",snap};
      edit(p=>{
        p.expert=true;
        for(let t=0;t<128;t++){
          const k=String(curChar.bank*64+t);
          const arr=finalTiles[t];
          if(arr.every((v,i)=>v===rawPairTiles[t][i])) delete p.chr[k];
          else p.chr[k]=arr;
        }
      });
      redrawCharacter();
      if(spriteSheetBank===curChar.bank) redrawSheet();
      status("✅ Image convertie sur « "+pose.name+" » ("+res.updated_tiles+" tuiles"+(res.bg_removed?" · fond supprimé auto":"")+extraMsg+").","ok");
    }catch(err){status(err.message,"error");}
    finally{convPoseBtn.disabled=false; undoGenBtn.disabled=!(spriteGenUndo && spriteGenUndo.bank===curChar.bank);}
  },"primary");
  const convBox=add(E("div","sprite-conv-box"),
    E("b","","🖼️ Convertir une image en sprite NES"),
    field("Image source (PNG, JPEG, WebP — photo, dessin ou pixel art)", impPoseInput),
    add(E("div","half"),
      field("Ajustement", convFitSel),
      add(E("div","field"), convTolLbl, convTolRng)
    ),
    checkbox("Supprimer automatiquement le fond uni (détection bordures)", convRemoveBg, v=>{convRemoveBg=v;}),
    checkbox("Propager automatiquement à toutes les animations après conversion", convAutoProp, v=>{convAutoProp=v;}),
    add(E("div","toolbar"), convPoseBtn)
  );
  const restPoseBtn=btn("Restaurer cette pose",()=>{
    const plist=curPoses();
    const pose=plist.find(p=>p.id===spritePoseIdx)||plist[0];
    edit(p=>{for(const sp of pose.sprites) delete p.chr[String(curChar.bank*64+sp.tile)];});
    redrawCharacter(); if(spriteSheetBank===curChar.bank) redrawSheet();
    status("Pose restaurée.","ok");
  });
  const restCharBtn=btn("Restaurer ce personnage",()=>{
    if(confirm("Annuler toutes les modifications sur "+curChar.name+" ?")){
      spriteGenUndo=null;
      edit(p=>{for(let t=0;t<128;t++) delete p.chr[String(curChar.bank*64+t)];});
      redrawCharacter(); if(spriteSheetBank===curChar.bank) redrawSheet();
      status("Personnage restauré.","ok");
    }
  });

  rebuildPoseStrip();

  main.append(panel("PARTIE 1 — Éditeur de personnage assemblé (vrai rendu match)",
    add(E("div","toolbar"), field("Personnage (paire 2 Ko)",charSel), checkbox("Afficher les cadres de tuiles 8×8",spriteGrid,v=>{spriteGrid=v;redrawCharacter()})),
    add(E("div","actionbar"), genAllBtn, undoGenBtn),
    add(E("div","meta-studio"),
      add(E("div"), poseTitle, add(E("div","meta-canvas-wrap"), mainCanvas), poseInfo),
      add(E("div"),
        E("div","label","Pinceau (cliquer / glisser directement sur le personnage)"),
        swBox,
        E("p","hint","0 = gomme (transparent) · 1 = contour/cheveux · 2 = short/détail · 3 = peau."),
        field("Palette aperçu — Corps / Peau (OAM Pal 1)", pal1Bar),
        field("Palette aperçu — Short / Maillot (OAM Pal 0)", pal0Bar),
        add(E("div","toolbar"), expPoseBtn, restPoseBtn, restCharBtn),
        convBox
      )
    ),
    poseStripLbl,
    poseStrip
  ));

  // --- PARTIE 2 : PLANCHES 2 Ko LISIBLES (16x8 TUILES = 128x64 px) — BALLON, ARBITRE, KABOOOM, VICTOIRE ---
  const allSheets=[...meta.sheets, ...meta.characters.map(c=>({id:c.id,name:"Planche complète · "+c.name,bank:c.bank,pal:c.pal1}))];
  let curSheet=allSheets.find(s=>s.bank===spriteSheetBank)||allSheets[0];
  spriteSheetBank=curSheet.bank;
  const sheetSel=select(allSheets.map(s=>[String(s.bank),s.name+" (Banques "+s.bank+"+"+(s.bank+1)+")"]),String(spriteSheetBank),async v=>{
    spriteSheetBank=+v; curSheet=allSheets.find(s=>s.bank===spriteSheetBank)||allSheets[0];
    spriteSheetPal=[...curSheet.pal]; await loadSheet();
  });
  const sheetCanvas=E("canvas"); sheetCanvas.width=128; sheetCanvas.height=64;
  const sheetPalBar=E("div","sprite-pal-bar"), sheetSw=E("div","swatches"), sheetInfo=E("div","hint","");

  function redrawSheet(){
    if(!sheetTiles.length) return;
    const cols=spriteSheetPal.map(rgbOf);
    const ctx=sheetCanvas.getContext("2d");
    for(let t=0;t<128;t++){
      const px=getTile(spriteSheetBank, sheetTiles, t);
      const tx=(t%16)*8, ty=Math.floor(t/16)*8;
      for(let i=0;i<64;i++){
        const c=cols[px[i]&3];
        ctx.fillStyle="rgb("+c.join(",")+")";
        ctx.fillRect(tx+(i%8),ty+(i>>3),1,1);
      }
    }
    const edited=Array.from({length:128},(_,t)=>project.chr[String(spriteSheetBank*64+t)]?1:0).reduce((a,b)=>a+b,0);
    sheetInfo.textContent="Planche 128×64 (16×8 tuiles = banques "+spriteSheetBank+"+"+(spriteSheetBank+1)+") · "+(edited?edited+" tuile(s) modifiée(s)":"originale ROM active");
  }
  function rebuildSheetSw(){
    sheetSw.replaceChildren();
    const names=["0 · Gomme","1 · Couleur 1","2 · Couleur 2","3 · Couleur 3"];
    for(let i=0;i<4;i++){
      const c=rgbOf(spriteSheetPal[i]);
      const chip=E("span","brush-chip");
      if(i===0) chip.style.background="repeating-conic-gradient(#334155 0% 25%, #0f172a 0% 50%) 50% / 10px 10px";
      else chip.style.backgroundColor="rgb("+c.join(",")+")";
      const b=add(E("button","brush-btn"+(i===spriteSheetColor?" chosen":"")), chip, E("span","",names[i]));
      b.type="button"; b.dataset.idx=String(i);
      b.onclick=()=>{spriteSheetColor=i; for(const ch of sheetSw.children)ch.classList.toggle("chosen",+ch.dataset.idx===i);};
      sheetSw.append(b);
    }
  }
  async function loadSheet(){
    const r=await api("/api/sprite/pair/"+spriteSheetBank+"/tiles");
    if(seq!==viewSeq) return;
    sheetTiles=r.tiles;
    makePalRow(spriteSheetPal, sheetPalBar, "C", ()=>{rebuildSheetSw(); redrawSheet();});
    rebuildSheetSw(); redrawSheet();
  }
  function paintSheet(e){
    const r=sheetCanvas.getBoundingClientRect();
    const x=Math.floor((e.clientX-r.left)*128/r.width), y=Math.floor((e.clientY-r.top)*64/r.height);
    if(x<0||x>=128||y<0||y>=64) return;
    const tid=Math.floor(y/8)*16+Math.floor(x/8), lx=x%8, ly=y%8;
    const t=Array.from(getTile(spriteSheetBank,sheetTiles,tid));
    if(t[ly*8+lx]===spriteSheetColor) return;
    t[ly*8+lx]=spriteSheetColor;
    const key=String(spriteSheetBank*64+tid);
    const same=t.every((v,i)=>v===sheetTiles[tid][i]);
    edit(p=>{p.expert=true; if(same) delete p.chr[key]; else p.chr[key]=t;});
    redrawSheet();
    if(spriteSheetBank===curChar.bank) redrawCharacter();
    status("Planche 2 Ko modifiée (Banques "+spriteSheetBank+"+"+(spriteSheetBank+1)+") · clique « ⬇ Compiler la ROM » pour exporter.","ok");
  }
  sheetCanvas.onpointerdown=e=>{sheetCanvas.setPointerCapture(e.pointerId); paintSheet(e);};
  sheetCanvas.onpointermove=e=>{if(e.buttons===1) paintSheet(e);};

  const expSheetBtn=btn("Exporter PNG 128×64",()=>{
    sheetCanvas.toBlob(b=>download("sprites_2k_"+spriteSheetBank+"_"+(spriteSheetBank+1)+".png",b));
  });
  const impSheetInput=E("input"); impSheetInput.type="file"; impSheetInput.accept="image/png,image/jpeg,image/webp";
  impSheetInput.onchange=async()=>{
    if(!impSheetInput.files[0]) return;
    try{
      const dataUrl=await fileURL(impSheetInput.files[0]);
      const curTiles=Array.from({length:128},(_,t)=>Array.from(getTile(spriteSheetBank,sheetTiles,t)));
      const res=await api("/api/sprites/convert-image",{
        image:dataUrl, bank:spriteSheetBank, mode:"sheet",
        pal1:spriteSheetPal, tiles:curTiles, remove_bg:true, bg_tolerance:38, fit_mode:"contain"
      });
      if(seq!==viewSeq) return;
      edit(p=>{
        p.expert=true;
        for(let t=0;t<128;t++){
          const key=String(spriteSheetBank*64+t);
          const arr=res.tiles[t];
          if(arr.every((v,i)=>v===sheetTiles[t][i])) delete p.chr[key];
          else p.chr[key]=arr;
        }
      });
      redrawSheet();
      if(spriteSheetBank===curChar.bank) redrawCharacter();
      status("Planche 128×64 convertie ("+res.updated_tiles+" tuile(s)"+(res.bg_removed?" · fond supprimé auto":"")+").","ok");
    }catch(err){status(err.message,"error");}
    impSheetInput.value="";
  };
  const restSheetBtn=btn("Restaurer planche",()=>{
    if(confirm("Annuler toutes les modifications de cette planche 2 Ko ?")){
      edit(p=>{for(let t=0;t<128;t++) delete p.chr[String(spriteSheetBank*64+t)];});
      redrawSheet(); if(spriteSheetBank===curChar.bank) redrawCharacter();
      status("Planche restaurée.","ok");
    }
  });

  main.append(panel("PARTIE 2 — Planches 2 Ko complètes (128×64 px : Ballon, Arbitre, KABOOOM!!, Victoire)",
    add(E("div","toolbar"), field("Planche 2 Ko",sheetSel), field("Palette aperçu",sheetPalBar)),
    add(E("div","sheet-canvas-wrap"), sheetCanvas),
    sheetInfo,
    add(E("div","toolbar"), sheetSw, expSheetBtn, restSheetBtn),
    field("Importer une planche PNG 128×64", impSheetInput)
  ));

  await Promise.all([loadCharPair(), loadSheet()]);
}

let musicFilter="bgm",musicTargetTrack=2;
async function musicPage(){
  let seq=viewSeq;
  main.append(title("Musique & Sons NES (APU 2A03)","Écoute toutes les musiques et effets sonores réels de la ROM chargée (synthèse 2A03 fidèle : Pulse 1/2, Triangle, Noise) et convertis n'importe quel fichier audio (MP3, WAV, OGG, FLAC, M4A, MIDI) en vraie musique NES jouable sur console réelle."));
  let [tData, data]=await Promise.all([api("/api/music/tracks"), api("/api/music/catalog")]);
  if(seq!==viewSeq) return;

  // --- PARTIE 1 : LECTEUR AUDIO NES EN DIRECT ---
  const player=E("audio"); player.controls=true; player.style.width="100%";
  const nowPlaying=E("div","hint","Clique sur « ▶ Écouter » sur n'importe quelle musique ou effet sonore ci-dessous.");
  let currentBlobUrl=null;
  async function playTrack(tr){
    nowPlaying.textContent="Synthèse NES 2A03 en cours : "+tr.name+"…";
    try{
      const r=await fetch("/api/music/play/"+tr.id,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({prg:project.prg||{}})});
      if(!r.ok){let d;try{d=await r.json()}catch{}throw Error(d?.error||r.statusText)}
      const blob=await r.blob();
      if(currentBlobUrl) URL.revokeObjectURL(currentBlobUrl);
      currentBlobUrl=URL.createObjectURL(blob);
      player.src=currentBlobUrl;
      player.play().catch(()=>{});
      const edited=!!(project.prg && project.prg["offset:"+parseInt(tr.prg_offset_hex,16).toString(16)]);
      nowPlaying.textContent="▶ Lecture NES 2A03 : "+tr.name+(edited?" (version convertie dans le projet)":" ("+tData.rom_name+")")+" · canaux : "+tr.channels.join(", ");
    }catch(e){nowPlaying.textContent="Erreur audio : "+e.message; status(e.message,"error");}
  }

  // --- PARTIE 2 : CONVERTISSEUR AUDIO (MP3/WAV/OGG/FLAC/MIDI) -> NES 2A03 ---
  const editableTracks=tData.tracks.filter(t=>t.editable);
  if(!editableTracks.some(t=>t.id===musicTargetTrack)) musicTargetTrack=editableTracks[0]?.id||2;
  const targetSel=select(editableTracks.map(t=>[String(t.id),t.name+" ("+t.max_bytes+" octets max)"]),String(musicTargetTrack),v=>{musicTargetTrack=+v;});
  const bpmInp=E("input"); bpmInp.type="number"; bpmInp.min=75; bpmInp.max=180; bpmInp.placeholder="Auto (détecté)";
  const audioFile=E("input"); audioFile.type="file"; audioFile.accept="audio/*,.mp3,.wav,.ogg,.flac,.m4a,.mid,.midi";
  const convOut=E("div","hint","Choisis un fichier audio (MP3, WAV, OGG, FLAC, M4A ou MIDI) : le moteur extrait la mélodie (Pulse 1), l'harmonie (Pulse 2), la basse (Triangle) et les percussions (Noise) dans le format natif Super Spike V'Ball.");
  const convBtn=btn("🎵 Convertir en musique NES (2A03) et appliquer",async()=>{
    if(!audioFile.files[0]){status("Choisis d'abord un fichier audio ou MIDI.","warn");return;}
    convBtn.disabled=true; convOut.textContent="Analyse spectrale et conversion en bytecode NES 2A03…";
    status("Conversion audio → NES 2A03 en cours…");
    try{
      const f=audioFile.files[0];
      const b64=bytesToB64(new Uint8Array(await f.arrayBuffer()));
      const res=await api("/api/music/convert",{track_id:musicTargetTrack,filename:f.name,audio:b64,bpm:bpmInp.value?+bpmInp.value:null});
      if(seq!==viewSeq) return;
      edit(p=>{p.expert=true; p.prg??={}; p.prg[res.prg_key]=res.prg_hex;});
      player.src=res.wav_url;
      player.play().catch(()=>{});
      nowPlaying.textContent="▶ Aperçu immédiat NES 2A03 : "+res.track_name+" ("+f.name+")";
      convOut.textContent="✅ Converti sur "+res.track_name+" · "+res.used_bytes+"/"+res.budget_bytes+" octets · "+res.bpm+" BPM · boucle "+res.loop_seconds+" s · notes P1:"+res.notes_p1+" P2:"+res.notes_p2+" Tri:"+res.notes_tri+" Batt:"+res.hits_noise+". Clique « ⬇ Compiler la ROM » pour exporter.";
      convOut.className="result-text ok";
      status("Musique NES convertie et appliquée ("+res.used_bytes+"/"+res.budget_bytes+" o).","ok");
      drawTracks();
    }catch(e){convOut.textContent=e.message; convOut.className="result-text error"; status(e.message,"error");}
    finally{convBtn.disabled=false;}
  },"primary");
  const undoTrackBtn=btn("↶ Annuler la conversion sur cette piste",()=>{
    const tr=editableTracks.find(t=>t.id===musicTargetTrack);
    if(!tr) return;
    const key="offset:"+parseInt(tr.prg_offset_hex,16).toString(16);
    if(!project.prg || !project.prg[key]){status("Aucune conversion en attente sur cette piste.","warn");return;}
    edit(p=>{delete p.prg[key];});
    convOut.textContent="Conversion annulée sur "+tr.name+".";
    convOut.className="hint";
    status("Piste musicale restaurée.","ok");
    drawTracks();
  });

  main.append(panel("PARTIE 1 — Lecteur NES 2A03 en direct ("+tData.rom_name+")", player, nowPlaying));
  main.append(panel("PARTIE 2 — Importer un fichier audio / MIDI → Musique NES réelle",
    add(E("div","half"), field("Piste musicale à remplacer", targetSel), field("Tempo BPM (facultatif)", bpmInp)),
    field("Fichier audio (MP3, WAV, OGG, FLAC, M4A ou MIDI)", audioFile),
    add(E("div","actionbar"), convBtn, undoTrackBtn),
    convOut
  ));

  // --- PARTIE 3 : LISTE DES 44 PISTES (BGM & SFX) ---
  const filterSel=select([["bgm","Musiques (BGM 01–20)"],["sfx","Effets sonores (SFX 01–24)"],["all","Toutes les pistes (44)"]],musicFilter,v=>{musicFilter=v; drawTracks();});
  const trackList=E("div","list");
  function drawTracks(){
    trackList.replaceChildren();
    for(const tr of tData.tracks.filter(x=>musicFilter==="all"||x.kind===musicFilter)){
      const key="offset:"+parseInt(tr.prg_offset_hex,16).toString(16);
      const inProj=!!(project.prg && project.prg[key]);
      const badge=inProj?"modifiée (projet)":(tr.modified_vs_original?"modifiée (ROM)":(tr.alias_of?"alias #"+tr.alias_of:(tr.kind==="bgm"?tr.max_bytes+" o":"SFX")));
      const row=add(E("div","team-row"),
        add(E("div"), E("b","",tr.name), E("div","hint",tr.header_cpu_hex+" · PRG "+tr.prg_offset_hex+" · canaux ["+tr.channels.join(",")+"]")),
        E("span","pill",badge),
        add(E("div","toolbar"),
          btn("▶ Écouter",()=>playTrack(tr),"primary"),
          ...(tr.editable?[btn("Cibler",()=>{musicTargetTrack=tr.id; targetSel.value=String(tr.id); status("Piste cible : "+tr.name,"ok");})]:[])
        )
      );
      trackList.append(row);
    }
  }
  drawTracks();
  main.append(panel("PARTIE 3 — Catalogue des musiques & effets sonores de la ROM", field("Afficher",filterSel), trackList));

  // --- PARTIE 4 : BANQUES PRG BRUTES (EXPERT) ---
  const prgDetails=E("details"); prgDetails.append(E("summary","","Options avancées — Banques PRG brutes 8 Kio (export / import .bin)"));
  let list=E("div","list");
  for(const b of data.banks){
    const row=add(E("div","team-row"), add(E("div"),E("b","", "PRG Bank "+b.bank+" ("+(b.audio?"AUDIO":"données")+")"+(b.modified_vs_original?" · MODIFIÉE":"")),E("div","hint",b.role+" · "+b.used_bytes+"/8192 octets utilisés ("+data.rom_name+")")), E("span","pill",b.modified_vs_original?"modifiée":(b.audio?"musique/SFX":"PRG")));
    const file=E("input"); file.type="file"; file.accept=".bin,application/octet-stream"; file.disabled=!project.expert;
    file.onchange=async()=>{ if(!file.files[0])return; try{ let buf=new Uint8Array(await file.files[0].arrayBuffer()); if(buf.length!==8192)throw Error("La banque PRG doit faire exactement 8192 octets"); let hex=[...buf].map(x=>x.toString(16).padStart(2,"0")).join(""); edit(p=>{p.prg??={};p.prg["bank:"+b.bank]=hex}); status("Banque PRG "+b.bank+" chargée dans le projet (expert). Compiler pour appliquer.","ok"); }catch(e){status(e.message,"error")}};
    const exp=btn("Exporter .bin",async()=>{ const r=await api("/api/prg/bank/"+b.bank); const bytes=Uint8Array.from(r.hex.match(/../g).map(x=>parseInt(x,16))); download("prg_bank_"+String(b.bank).padStart(2,"0")+".bin",new Blob([bytes],{type:"application/octet-stream"})); });
    const clear=btn("Retirer modif",()=>{edit(p=>{if(p.prg)delete p.prg["bank:"+b.bank]}); status("Modification PRG retirée.","ok");});
    row.append(add(E("div","toolbar"),exp,file,clear)); list.append(row);
  }
  let expert=checkbox("Mode expert PRG (autoriser import/remplacement brut des banques)",project.expert,v=>edit(p=>p.expert=v,true));
  prgDetails.append(expert, list);
  main.append(panel("PARTIE 4 — Banques PRG (expert)", prgDetails));
}

async function archPage(){
 let seq=viewSeq;
 let a=await api("/api/architecture");if(seq!==viewSeq)return;
 main.append(title("Explorateur ROM & Moteur NES (MMC3)","Cartographie technique live extraite directement de "+a.active_rom_name+" ("+(a.is_original?"ROM originale":"ROM modifiée")+") : 16 banques PRG ("+a.prg_kib+" Kio), "+a.chr_kib+" banques CHR ("+a.chr_kib+" Kio), ordonnanceur NMI, RAM et moteur multi-split 4 bandes."));
 let cards=E("div","cards");
 for(let [k,v,sub] of [["ROM active",a.active_rom_name,a.is_original?"Originale vérifiée":"Modifiée · SHA "+a.active_rom_sha.slice(0,12)],["PRG ROM",a.prg_kib+" Kio","16 banques 8 Kio · RLE sans perte Banks 7 & 11"],["CHR ROM",a.chr_kib+" Kio",a.empty_chr_banks.length+" banques 1 Kio vides sur "+a.chr_kib],["Terrains MMC3 actifs",a.active_mmc3_stages.length+" / 8",a.active_mmc3_stages.length?a.active_mmc3_stages.join(", "):"Aucun terrain 4-Bandes dans cette ROM"]])
  cards.append(add(E("div","card"),E("small","",k),E("strong","",v),E("small","",sub)));
 main.append(cards);
 main.append(panel("Cartographie des 16 banques PRG (8 Kio)",E("pre","summary-lines",a.prg_banks.map(b=>"Bank "+String(b.bank).padStart(2," ")+" ("+b.prg_offset+") · "+String(b.used_bytes).padStart(4," ")+"/8192 o · libres:"+String(b.free_zero_run).padStart(4," ")+" o · tag $BFFF="+b.last_byte_tag+" · "+b.role).join("\n"))));
 main.append(panel("Ordonnanceur VBlank NMI ($0516) & Carte RAM moteur",E("pre","summary-lines","--- Tâches VBlank ($0516) ---\n"+a.nmi_tasks.map(t=>"Bit "+t.bit+" → "+t.addr+" : "+t.role).join("\n")+"\n\n--- Registres & RAM clés ---\n"+a.ram_map.map(r=>r.addr.padEnd(18," ")+" : "+r.role).join("\n"))));
}
async function compile(){
 if(busy)return;busy=true;$("#build").disabled=true;status("Compilation et vérification IPS…");
 let body=$("#resultBody");body.replaceChildren(E("p","","Compilation locale en cours…"));$("#result").showModal();
 try{lastCompile=await api("/api/compile",project);let r=lastCompile.report;let hasMmc3=r.modified_ranges.some(a=>a.category==="stage_engine_mmc3");body.replaceChildren(add(E("div","cards"),add(E("div","card"),E("small","","Octets modifiés"),E("strong","",r.total_bytes_changed)),add(E("div","card"),E("small","","Moteur / Code"),E("strong","ok",hasMmc3?"MMC3 Split (NES réelle)":(r.incremental_base?"Incrémental ("+r.incremental_base+")":"Intact")))),E("p","digest",r.patched_sha256),add(E("div","toolbar"),btn("Télécharger ROM .nes",()=>download("super_spike_custom.nes",b64Blob(lastCompile.rom,"application/octet-stream")),"primary"),btn("Télécharger patch IPS",()=>download("super_spike_custom.ips",b64Blob(lastCompile.patch,"application/octet-stream"))),btn("Rapport JSON",()=>download("diff_report.json",new Blob([JSON.stringify(r,null,2)],{type:"application/json"}))),btn("📥 Charger dans l'éditeur",async()=>{try{await api("/api/rom/load",{rom:lastCompile.rom,name:"super_spike_custom.nes"});cat=await api("/api/catalog");updateSourceBadge();$("#result").close();status("ROM compilée chargée comme ROM active.","ok");render()}catch(err){status(err.message,"error")}})),E("pre","summary-lines",r.modified_ranges.map(a=>a.category+" · "+a.file_offset_start_hex+"–"+a.file_offset_end_hex+" ("+a.length_bytes+" oct.)").join("\n")||"Aucune modification."));status("Compilation valide · IPS réappliqué avec succès","ok")}
 catch(e){body.replaceChildren(E("p","error",e.message));status("Compilation refusée : "+e.message,"error")}finally{busy=false;$("#build").disabled=false}
}
$("#closeResult").onclick=()=>$("#result").close();$("#build").onclick=compile;
$("#undo").onclick=()=>{if(hist.length){future.push(clone(project));project=hist.pop();revision++;counts();render()}};
$("#redo").onclick=()=>{if(future.length){hist.push(clone(project));project=future.pop();revision++;counts();render()}};
$("#reset").onclick=()=>{if(confirm("Créer un projet vide ? Les modifications non exportées seront perdues.")){edit(()=>{project=fresh()},true)}};
$("#saveProject").onclick=async()=>{
 try{
  const r=await api("/api/project/save",project);
  download("spike_project.json",new Blob([JSON.stringify(project,null,2)],{type:"application/json"}));
  status("Projet sauvegardé sur disque ("+r.path+") et téléchargé.","ok");
 }catch(e){
  download("spike_project.json",new Blob([JSON.stringify(project,null,2)],{type:"application/json"}));
  status("Projet téléchargé (erreur sauvegarde locale : "+e.message+")","warn");
 }
};
$("#loadProject").onclick=()=>$("#projectFile").click();$("#projectFile").onchange=async e=>{let f=e.target.files[0];if(!f)return;try{let j=JSON.parse(await f.text());if(j.source_sha256!==cat.sha)throw Error("SHA-256 de projet incompatible");for(let k of ["teams","affiliations","stages","screens","chr"])if(k in j&&(!j[k]||typeof j[k]!=="object"||Array.isArray(j[k])))throw Error("Projet invalide : "+k);edit(()=>{project={...fresh(),...j}; if(!project.quebec_map) project.quebec_map=defaultQuebecMap();},true);status("Projet chargé","ok")}catch(err){status(err.message,"error")}e.target.value=""};
$("#verifyROM").onclick=()=>$("#romFile").click();$("#romFile").onchange=async e=>{let f=e.target.files[0];if(!f)return;try{
  let buf=await f.arrayBuffer();
  const b64=bytesToB64(new Uint8Array(buf));
  const r=await api("/api/rom/load",{rom:b64,name:f.name});
  cat=await api("/api/catalog");
  updateSourceBadge();
  status((r.is_original?"ROM originale chargée":"ROM modifiée chargée : "+f.name+(r.expanded?" (MMC3 256 Kio CHR)":"")+" — toutes les ressources affichées proviennent de cette ROM"),"ok");
  render();
}catch(err){status(err.message,"error")}e.target.value=""};
for(let n of document.querySelectorAll("nav button"))n.onclick=()=>switchPage(n.dataset.page);
(async()=>{try{
  cat=await api("/api/catalog");project=fresh();
  try{const d=await api("/api/project/default"); if(d && d.project){project={...fresh(),...d.project}; if(!project.quebec_map) project.quebec_map=defaultQuebecMap(); status("Projet chargé automatiquement ("+(d.path||"spike_project.json")+") — Carte du Québec & 50 villes actives.","ok");}}
  catch(e){ console.warn("default project",e); }
  updateSourceBadge();counts();render();
}catch(e){main.textContent=e.message;status(e.message,"error")}})();
