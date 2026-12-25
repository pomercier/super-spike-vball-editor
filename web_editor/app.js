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
function counts(){let n=["teams","affiliations","stages","screens","chr","prg"].reduce((s,k)=>s+Object.keys(project[k]||{}).length,0);$("#counts").textContent=n+" entrées personnalisées · aucun changement source";$("#undo").disabled=!hist.length;$("#redo").disabled=!future.length}
function fresh(){return {source_sha256:cat.sha,teams:{},affiliations:{},stages:{},screens:{},chr:{},prg:{},expert:false}}
function edit(fn,refresh=false){revision++;hist.push(clone(project));if(hist.length>24)hist.shift();future=[];fn(project);lastCompile=null;counts();if(refresh)render()}
function set(key,id,k,v){edit(p=>{p[key][id]??={};p[key][id][k]=v})}
async function api(path,body){let r=await fetch(path,body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});if(!r.ok){let d;try{d=await r.json()}catch{}throw Error(d?.error||r.statusText)}return r.json()}
function download(name,blob){let a=E("a");a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
function b64Blob(s,type){return new Blob([Uint8Array.from(atob(s),c=>c.charCodeAt(0))],{type})}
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
 main.append(panel("ROM source vérifiée",E("p","digest",cat.sha),E("p","","Source locale vérifiée. Aucune donnée envoyée sur internet.")));
}
function teams(){
 main.append(title("Équipes et noms","Modifier les duos, les adversaires, les affiliations et les abréviations. Les noms utilisent les caractères et dimensions prouvés du jeu."));
 let q=E("input");q.placeholder="Filtrer les noms…";let l=E("div","list"),a=E("div","list");
 function redraw(){let filter=q.value.toUpperCase();l.replaceChildren();a.replaceChildren();
 for(let t of cat.teams.filter(t=>t.name.includes(filter)||t.id.toUpperCase().includes(filter))){
  let cur=project.teams[t.id]||{},n=input(cur.name??t.name,v=>set("teams",t.id,"name",v.toUpperCase())),abbr=t.abbreviation===null?E("span","hint","—"):input(cur.abbr??t.abbreviation,v=>set("teams",t.id,"abbr",v.toUpperCase()),3);
  l.append(add(E("div","team-row"),add(E("div"),E("b","",t.name),E("div","hint",t.category==="playable"?"Limites: "+t.limits.join(" / ")+" · conserver /":"Largeur: "+t.limits[0]+" colonnes")),n,abbr));
 }
 for(let t of cat.affiliations.filter(t=>t.name.includes(filter)||t.abbr.includes(filter))){
  let cur=project.affiliations[t.id]||{};a.append(add(E("div","team-row"),E("b","",t.name),input(cur.name??t.name,v=>set("affiliations",t.id,"name",v.toUpperCase()),14),input(cur.abbr??t.abbr,v=>set("affiliations",t.id,"abbr",v.toUpperCase()),2)))
 }};q.oninput=redraw;main.append(field("Filtre",q),panel("Duos et Coupe du monde",l),panel("Affiliations d'États — circuit américain lié",a));redraw()
}
function makePalette(data,safe,change){
 let root=E("div","palette");
 for(let i=0;i<16;i++){let v=parseInt(data[i],16),sm=E("div","sample");sm.style.backgroundColor="rgb("+cat.palette[v].join(",")+")";let sel=select(cat.palette.map((c,k)=>[k.toString(16).padStart(2,"0"),k.toString(16).toUpperCase().padStart(2,"0")]),data[i],x=>{data[i]=x;sm.style.backgroundColor="rgb("+cat.palette[parseInt(x,16)].join(",")+")";change([...data])});sel.disabled=!safe.includes(i);root.append(add(E("div",sel.disabled?"lock":""),sm,sel,E("small","hint",i+(sel.disabled?" · fixe":" · libre"))))}
 return root
}
async function resourcePage(kind){
 const key=kind==="stage"?"stages":"screens",items=kind==="stage"?cat.stages:cat.groups;
 let id=selection[key]||items[0].id;selection[key]=id;let s=items.find(x=>x.id===id),cur=project[key][id]||{},seq=viewSeq,context=s.contexts?.[0]?.id;
 // Load real values from currently loaded ROM (so modified ROM shows its actual state).
 let romVals=null; try{ if(kind==="stage"){ const rs=await api("/api/rom/status"); if(rs && !rs.is_original){ romVals=await api("/api/rom/stage_values/"+id); } } }catch(e){}
 if(romVals && !cur.palette && romVals.palette) { cur={...cur, palette:romVals.palette}; }
 if(romVals && !cur.name && romVals.name && romVals.name!==s.name) { cur={...cur, name:romVals.name}; }
 main.append(title(kind==="stage"?"Atelier des terrains":"Carte, portraits et illustrations",kind==="stage"?"Neuf décors panoramiques. Les zones de gameplay restent verrouillées.":"Douze groupes d'écrans, avec les curseurs et la navigation préservés en mode sûr."));
 let chooser=select(items.map(x=>[x.id,x.name+(x.indices?" · "+x.indices.join(","):"")]),id,v=>{selection[key]=v;render()});
 let summary=add(E("div","toolbar"),E("span","pill",s.slots+" tuiles autorisées"),E("span","pill",kind==="stage"?"512×240":"256×240"),E("span","pill",kind==="stage"?"392 px visibles":s.contexts.length+" contexte(s)"));
 main.append(field("Ressource",chooser),summary);
 let canvas=E("canvas"),box=add(E("div","previewbox"),canvas),ctx=canvas.getContext("2d"),source=null,preview=null,mask=null,overlay=null,showMask=false,grid=false,camera=false,scroll=0,drawMode=false,erase=false,brush=0x30,width=kind==="stage"?512:256,height=240;
 let refURL="/api/resource/"+kind+"/"+id+"/ref",maskURL="/api/resource/"+kind+"/"+id+"/mask",image_kind=cur.image_kind||(kind==="stage"?"panorama":"photo");
 let out=E("div","result-text","Référence originale · la prévisualisation compilée montre le rendu PPU réel (tuiles/palette/attributs NES)");
 let view=panel("PARTIE 1 — Aperçu NES (ce que la console affichera)",box);
 let refresh=()=>{if(seq!==viewSeq)return;canvas.width=camera?256:width;canvas.height=height;ctx.imageSmoothingEnabled=false;let x=camera?scroll:0;let image=preview||source;if(image)ctx.drawImage(image,x,0,canvas.width,height,0,0,canvas.width,height);
  if(overlay&&!preview)ctx.drawImage(overlay,x,0,canvas.width,height,0,0,canvas.width,height);
  if(showMask&&mask){let mc=E("canvas");mc.width=width;mc.height=height;let m=mc.getContext("2d");m.drawImage(mask,0,0);let im=m.getImageData(x,0,canvas.width,height);for(let i=0;i<im.data.length;i+=4){let a=im.data[i]===255?0:80;im.data[i]=185;im.data[i+1]=28;im.data[i+2]=46;im.data[i+3]=a}let t=E("canvas");t.width=canvas.width;t.height=height;t.getContext("2d").putImageData(im,0,0);ctx.drawImage(t,0,0)}
  if(grid){ctx.strokeStyle="#78e8e8aa";ctx.lineWidth=.35;for(let k=-(x%8);k<canvas.width;k+=8){ctx.beginPath();ctx.moveTo(k,0);ctx.lineTo(k,height);ctx.stroke()}for(let y=0;y<height;y+=8){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(canvas.width,y);ctx.stroke()}}
  if(attrGrid){ctx.strokeStyle="#ffcc6688";ctx.lineWidth=.6;for(let k=-(x%16);k<canvas.width;k+=16){ctx.beginPath();ctx.moveTo(k,0);ctx.lineTo(k,height);ctx.stroke()}for(let y=0;y<height;y+=16){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(canvas.width,y);ctx.stroke()}}
  if(id==="map"&&mark){ctx.strokeStyle="#f9ffbf";ctx.lineWidth=.8;for(let pos of Object.values(cat.cursor_positions)){ctx.beginPath();ctx.arc(pos.x+4,pos.y+4,2.6,0,2*Math.PI);ctx.stroke()}}
  canvas.style.width = nes1x ? (canvas.width+"px") : "";
  canvas.style.height = nes1x ? (canvas.height+"px") : "";
 };
 let mark=false,attrGrid=false,nes1x=false;
 let vt=add(E("div","view-tools"),checkbox("Masque protégé",false,v=>{showMask=v;refresh()}),checkbox("Grille 8×8",false,v=>{grid=v;refresh()}),checkbox("Attributs 16×16 (PPU)",false,v=>{attrGrid=v;refresh()}),checkbox("NES 1:1",false,v=>{nes1x=v;refresh()}));
 if(kind==="stage"){let r=E("input");r.type="range";r.min=0;r.max=136;r.value=72;r.disabled=true;r.oninput=()=>{scroll=+r.value;refresh()};vt.append(checkbox("Caméra",false,v=>{camera=v;scroll=+r.value;r.disabled=!v;refresh()}),r)}
 if(id==="map")vt.append(checkbox("Repères des 50 États",false,v=>{mark=v;refresh()}));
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

 if(s.contexts?.length>1){view.append(field("Contexte",select(s.contexts.map(c=>[c.id,c.id.replace("p2_stage_","Circuit ").replace("p3_state_probe_states","Sélection des États")]),context,async v=>{context=v;preview=null;try{const r=await api("/api/rom/preview",{kind,id,context:v});source=await img(r.image);out.textContent=r.is_original?"État actuel : ROM originale.":"État actuel : ROM modifiée chargée ("+(r.name||"")+")";}catch(err){source=await img("/api/resource/screen/"+id+"/context-"+v);}refresh()})))}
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
 let format=select([...(kind==="stage"?[["panorama","Panorama complet · optimisation NES"]]:[]),["photo","Image à recadrer automatiquement"],["overlay","Overlay NES transparent (dimensions exactes)"],["sheet","Planche de tuiles 128×128"]],image_kind,v=>{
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
 let po={trim:true,auto_palette:true,expanded:false,resampling:"pixel",placement:"scene",optimization_goal:s.mmc3_supported?"scenery":"balanced",preserve_animated:true,high_fidelity:false,mmc3_split:false,animate_crowd:true,fidelity_palette:"auto_smart",casing_art:true,crowd_color:true,crowd_detail:true,crop:[0,0,0,0],...(cur.panorama_options||{})};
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
 controls.append(drop,add(E("div","toolbar"),btn("Template PNG",()=>{let a=E("a");a.href="/api/resource/"+kind+"/"+id+"/template";a.download=id+"_template.png";a.click()}),btn("Planche CHR",()=>{let a=E("a");a.href="/api/resource/"+kind+"/"+id+"/sheet";a.download=id+"_chr.png";a.click()}),btn("Retirer image",()=>{edit(p=>{if(p[key][id])delete p[key][id].image});invalidate();drop.lastChild.textContent="Aucune image importée"})));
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
  if(busy)return;
  if(!project[key][id]?.image||format.value!=="panorama"){status("Importer d’abord une image en mode panorama.","warn");return}
  busy=true;let rev=revision;maxButton.disabled=true;out.textContent="Recherche des meilleures conversions NES…";status("Comparaison des palettes, des motifs et des compressions…");
  try{
   let r=await api("/api/stage-optimize",{project,id});
   if(seq!==viewSeq||rev!==revision)return;
   edit(p=>{p[key][id].panorama_options=clone(r.options)});
   optimizedPreview={id,revision,result:r};
   render();
   status("Décor remplacé · "+r.optimization.tested+" conversions valides comparées.","ok");
  }catch(e){out.textContent=e.message;out.className="result-text error";status("Optimisation refusée — "+e.message,"error")}
  finally{busy=false;maxButton.disabled=false}
 }
 let maxButton=btn("✨ Auto-convertir l'image en décor NES (qualité max)",optimizeImage,"primary");
 if(kind==="stage")panoramaOptions.append(maxButton,optimizationBox);
 let pv=btn("✅ Mettre à jour l'aperçu NES",async()=>{if(busy)return;busy=true;let rev=revision;pv.disabled=true;out.textContent="Conversion et validation RLE…";out.className="result-text";try{let r=await api("/api/preview",{project,kind,id,context});if(seq===viewSeq&&rev===revision){preview=await img(r.image);drawMode=false;refresh();out.textContent="Conversion valide · "+r.report.total_bytes_changed+" octets modifiés (projet complet)";out.className="result-text ok";
 if(r.target&&r.report.panoramas?.[id])renderComparison(await img(r.target),preview,r.report.panoramas[id]);else comparison.hidden=true;
 status("Prévisualisation compilée","ok")}}catch(e){out.textContent=e.message;out.className="result-text error";status("Import refusé — "+e.message,"error")}finally{busy=false;pv.disabled=false}},"primary");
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
  if(s.mmc3_supported&&po.mmc3_split){
   let basePal=po.custom_palette||s.palette;
   let all16=Array.from({length:16},(_,i)=>i);
   let resetPal=btn("Revenir en palette automatique",()=>{delete po.custom_palette;opt("custom_palette",undefined);render()});
   resetPal.disabled=!po.custom_palette;
   side.append(panel("PARTIE 4 — Palette NES (16 couleurs)",makePalette([...basePal],all16,x=>{x[4]=x[8]=x[12]=x[0];po.custom_palette=x;opt("custom_palette",x)}),add(E("div","toolbar"),resetPal),E("p","hint","Toutes les 16 couleurs NES (ciel, sable du terrain, boîtier, cadre, bannières) sont modifiables en mode MMC3. Les indices 0/4/8/12 partagent la couleur de fond universelle 2C02.")));
  }else{
   side.append(panel("PARTIE 4 — Palette NES du terrain",makePalette([...(cur.palette||s.palette)],s.palette_editable,x=>set(key,id,"palette",x)),E("p","hint",s.mmc3_supported?"Active le moteur MMC3 dans les options Haute fidélité pour déverrouiller les 16 couleurs du terrain.":(s.dynamic?"Palette animée verrouillée.":"En mode panorama classique, le moteur sélectionne les couleurs autorisées."))));
  }
 }
 else{for(let p of s.palettes){let arr=(cur.palettes?.[p.prg_offset_hex]||p.original_hex).match(/../g);side.append(panel("Palette de l'écran",makePalette(arr,p.editable_indices,a=>edit(pr=>{pr[key][id]??={};pr[key][id].palettes??={};pr[key][id].palettes[p.prg_offset_hex]=a.join("")}))))}}
  if(kind=="stage"){
   let deco=E("div"); let decoBtn=btn("Décomposer le décor (nametable/palette/banques)",async()=>{try{decoBtn.disabled=true;let d=await api("/api/decor/decompose/"+id); deco.replaceChildren(E("pre","summary-lines",JSON.stringify({stage:d.stage,name:d.name,banks:d.banks,palette:d.palette,editable_indices:d.editable_indices,editable_cells:d.editable_cells.length,streams:d.streams},null,2))); status("Décor décomposé.","ok");}catch(e){status(e.message,"error")}finally{decoBtn.disabled=false}});
   side.append(panel("PARTIE 3 — Décomposer le décor (détails techniques)",add(E("div","toolbar"),decoBtn,btn("Exporter JSON",async()=>{let d=await api("/api/decor/decompose/"+id);download(id+"_decompose.json",new Blob([JSON.stringify(d,null,2)],{type:"application/json"}));})),deco,E("p","hint","Affiche les banques CHR BG, la palette, les cellules/streams RLE (CPU/PPU) du décor. Utile pour modifier précisément chaque élément.")));
  }
  const hasEdits = !!(project[key] && project[key][id] && Object.keys(project[key][id]).length>0);
  if(hasEdits && !preview){ out.textContent="Modifications trouvées dans le projet — affichage du rendu NES réel..."; setTimeout(()=>{ try{ pv.click(); }catch(e){} }, 60); }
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
 main.append(title("Graphiques CHR — mode expert","Accès aux 8 192 tuiles de la ROM. Les modifications s'appliquent à toutes les utilisations physiques d'une tuile. Les coordonnées, le code et les banques restent inchangés."));
 let expert=checkbox("J'assume les effets sur les ressources partagées et les éléments protégés",project.expert,v=>edit(p=>p.expert=v,true));main.append(panel("Accès avancé",E("p","warn","Ce mode peut modifier des sprites, polices, logos, titres, HUD, filet ou terrain. Les visuels ne sont pas garantis sans effet de bord. Utiliser les ateliers sûrs pour les ressources cartographiées."),expert));
 let choose=select(Array.from({length:128},(_,i)=>[String(i),"Banque "+i.toString(16).toUpperCase().padStart(2,"0")+" · "+i]),String(currentBank),v=>{currentBank=+v;currentTile=0;render()});
 main.append(field("Banque CHR de 1 Kio",choose),E("p","hint",cat.bank_usage[String(currentBank)].join(" · ")||"Usage non cartographié dans les traces; édition expert uniquement."));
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
async function spritesPage(){
  let seq=viewSeq;
  main.append(title("Sprites / OBJ — décomposition","Décompose les banques CHR utilisées par les sprites (joueurs, balle, filet, HUD) et les arrière-plans. Aperçu avec palette, export/import par banque. Modifications réelles via CHR expert / projet."));
  let data=await api("/api/sprites/catalog"); if(seq!==viewSeq) return;
  let pal=["0F","30","16","0F"]; let role="all";
  let controls=add(E("div","toolbar"), field("Filtre",select([["all","Toutes les banques"],["sprite","Sprites/OBJ"],["background","Fond / décor"],["shared","Partagées"],["other","Autres"],["empty","Vides"]],role,v=>{role=v;draw()})),
    field("Palette aperçu (4 couleurs)", (()=>{let w=E("div","toolbar"); for(let i=0;i<4;i++){let inp=E("input");inp.value=pal[i];inp.maxLength=2;inp.size=2;inp.onchange=()=>{pal[i]=inp.value.toUpperCase().padStart(2,"0");draw()}; w.append(inp);} return w;})()));
  let grid=E("div","cards");
  function draw(){ grid.replaceChildren(); for(const b of data.banks.filter(b=>role==="all"||b.role===role)){
    const card=add(E("div","card"),E("small","", "Banque "+b.bank.toString(16).toUpperCase().padStart(2,"0")+" (#"+b.bank+")"),E("strong","",b.role),E("small","",(b.labels.slice(0,3).join(" · ")||"non cartographié")));
    const im=E("img"); im.style.width="128px"; im.style.imageRendering="pixelated"; im.style.background="#000"; im.src="/api/sprite/preview/"+b.bank+"?pal="+pal.join(","); card.append(im);
    const bar=add(E("div","toolbar"), btn("Ouvrir en CHR",()=>{currentBank=b.bank; currentTile=0; switchPage("chr");}), btn("PNG",()=>{let a=E("a");a.href="/api/resource/chr/"+b.bank+"/png";a.download="chr_bank_"+b.bank+".png";a.click();}), btn("Exporter brut",async()=>{let r=await api("/api/resource/chr/"+b.bank+"/tiles"); download("chr_bank_"+b.bank+".json",new Blob([JSON.stringify(r,null,2)],{type:"application/json"}));}));
    card.append(bar); grid.append(card);
  }}
  main.append(panel("PARTIE 1 — Choisir une banque CHR (sprites/décors)",controls,grid,E("p","hint","Les banques OBJ/sprites sont utilisées par les joueurs, ballon, arbitre, filet, HUD. Les modifier en mode expert peut affecter plusieurs écrans si partagées. L'aperçu utilise la palette choisie (indices NES 00-3F).")));
  draw();
}

async function musicPage(){
  let seq=viewSeq;
  main.append(title("Musique / Sons / PRG — décomposition","Banques PRG audio et données. Export/import brut de même taille (expert) pour modifier musique/SFX sans déplacer les pointeurs. Toute modification PRG est sensible : conserver la taille exacte."));
  let data=await api("/api/music/catalog"); if(seq!==viewSeq) return;
  let list=E("div","list");
  for(const b of data.banks){
    const row=add(E("div","team-row"), add(E("div"),E("b","", "PRG Bank "+b.bank+" ("+(b.audio?"AUDIO":"données")+")"),E("div","hint",b.role+" · "+b.used_bytes+"/8192 octets utilisés")), E("span","pill",b.audio?"musique/SFX":"PRG"));
    const file=E("input"); file.type="file"; file.accept=".bin,application/octet-stream"; file.disabled=!project.expert;
    file.onchange=async()=>{ if(!file.files[0])return; try{ let buf=new Uint8Array(await file.files[0].arrayBuffer()); if(buf.length!==8192)throw Error("La banque PRG doit faire exactement 8192 octets"); let hex=[...buf].map(x=>x.toString(16).padStart(2,"0")).join(""); edit(p=>{p.prg??={};p.prg["bank:"+b.bank]=hex}); status("Banque PRG "+b.bank+" chargée dans le projet (expert). Compiler pour appliquer.","ok"); }catch(e){status(e.message,"error")}};
    const exp=btn("Exporter .bin",async()=>{ const r=await api("/api/prg/bank/"+b.bank); const bytes=Uint8Array.from(r.hex.match(/../g).map(x=>parseInt(x,16))); download("prg_bank_"+String(b.bank).padStart(2,"0")+".bin",new Blob([bytes],{type:"application/octet-stream"})); });
    const clear=btn("Retirer modif",()=>{edit(p=>{if(p.prg)delete p.prg["bank:"+b.bank]}); status("Modification PRG retirée.","ok");});
    row.append(add(E("div","toolbar"),exp,file,clear)); list.append(row);
  }
  let expert=checkbox("Mode expert PRG (autoriser import/remplacement brut des banques)",project.expert,v=>edit(p=>p.expert=v,true));
  main.append(panel("PARTIE 1 — Banques PRG (musique / sons / données)",expert,E("p","warn","Les banques 0-1 contiennent le moteur audio APU et les séquences musicales/SFX. Remplacement uniquement à taille identique (8192 o) — aucune relocalisation, pointeurs intacts. Tester dans FCEUX (musique + SFX + gameplay) avant usage."),list));
}

async function archPage(){
 let seq=viewSeq;
 main.append(title("Explorateur ROM & Moteur NES (MMC3)","Cartographie technique live extraite directement de original.nes : 16 banques PRG (128 Kio), 128→256 banques CHR TLROM, ordonnanceur NMI, RAM et moteur multi-split 4 bandes (IRQ y=48/72/96)."));
 let a=await api("/api/architecture");if(seq!==viewSeq)return;
 let cards=E("div","cards");
 for(let [k,v,sub] of [["Mapper",a.mapper,"3 IRQ HBlank chaînés (y=48, 72, 96)"],["PRG ROM",a.prg_kib+" Kio","16 banques 8 Kio · RLE sans perte Banks 7 & 11"],["CHR ROM",a.chr_kib+" → 256 Kio","TLROM standard · 8 banques privées / terrain"],["Terrains MMC3",Object.keys(a.mmc3_stages).length+" / 8","508 tuiles uniques + public animé · 8 simultanés"]])
  cards.append(add(E("div","card"),E("small","",k),E("strong","",v),E("small","",sub)));
 main.append(cards);
 main.append(panel("Cartographie des 16 banques PRG (8 Kio)",E("pre","summary-lines",a.prg_banks.map(b=>"Bank "+String(b.bank).padStart(2," ")+" ("+b.prg_offset+") · "+String(b.used_bytes).padStart(4," ")+"/8192 o · libres:"+String(b.free_zero_run).padStart(4," ")+" o · tag $BFFF="+b.last_byte_tag+" · "+b.role).join("\n"))));
 main.append(panel("Ordonnanceur VBlank NMI ($0516) & Carte RAM moteur",E("pre","summary-lines","--- Tâches VBlank ($0516) ---\n"+a.nmi_tasks.map(t=>"Bit "+t.bit+" → "+t.addr+" : "+t.role).join("\n")+"\n\n--- Registres & RAM clés ---\n"+a.ram_map.map(r=>r.addr.padEnd(18," ")+" : "+r.role).join("\n"))));
}
async function compile(){
 if(busy)return;busy=true;$("#build").disabled=true;status("Compilation et vérification IPS…");
 let body=$("#resultBody");body.replaceChildren(E("p","","Compilation locale en cours…"));$("#result").showModal();
 try{lastCompile=await api("/api/compile",project);let r=lastCompile.report;let hasMmc3=r.modified_ranges.some(a=>a.category==="stage_engine_mmc3");body.replaceChildren(add(E("div","cards"),add(E("div","card"),E("small","","Octets modifiés"),E("strong","",r.total_bytes_changed)),add(E("div","card"),E("small","","Moteur / Code"),E("strong","ok",hasMmc3?"MMC3 Split (NES réelle)":"Intact"))),E("p","digest",r.patched_sha256),add(E("div","toolbar"),btn("Télécharger ROM .nes",()=>download("super_spike_custom.nes",b64Blob(lastCompile.rom,"application/octet-stream")),"primary"),btn("Télécharger patch IPS",()=>download("super_spike_custom.ips",b64Blob(lastCompile.patch,"application/octet-stream"))),btn("Rapport JSON",()=>download("diff_report.json",new Blob([JSON.stringify(r,null,2)],{type:"application/json"})))),E("pre","summary-lines",r.modified_ranges.map(a=>a.category+" · "+a.file_offset_start_hex+"–"+a.file_offset_end_hex+" ("+a.length_bytes+" oct.)").join("\n")||"Aucune modification."));status("Compilation valide · IPS réappliqué avec succès","ok")}
 catch(e){body.replaceChildren(E("p","error",e.message));status("Compilation refusée : "+e.message,"error")}finally{busy=false;$("#build").disabled=false}
}
$("#closeResult").onclick=()=>$("#result").close();$("#build").onclick=compile;
$("#undo").onclick=()=>{if(hist.length){future.push(clone(project));project=hist.pop();revision++;counts();render()}};
$("#redo").onclick=()=>{if(future.length){hist.push(clone(project));project=future.pop();revision++;counts();render()}};
$("#reset").onclick=()=>{if(confirm("Créer un projet vide ? Les modifications non exportées seront perdues.")){edit(()=>{project=fresh()},true)}};
$("#saveProject").onclick=()=>download("spike_project.json",new Blob([JSON.stringify(project,null,2)],{type:"application/json"}));
$("#loadProject").onclick=()=>$("#projectFile").click();$("#projectFile").onchange=async e=>{let f=e.target.files[0];if(!f)return;try{let j=JSON.parse(await f.text());if(j.source_sha256!==cat.sha)throw Error("SHA-256 de projet incompatible");for(let k of ["teams","affiliations","stages","screens","chr"])if(k in j&&(!j[k]||typeof j[k]!=="object"||Array.isArray(j[k])))throw Error("Projet invalide : "+k);edit(()=>{project={...fresh(),...j}},true);status("Projet chargé","ok")}catch(err){status(err.message,"error")}e.target.value=""};
$("#verifyROM").onclick=()=>$("#romFile").click();$("#romFile").onchange=async e=>{let f=e.target.files[0];if(!f)return;try{
  let buf=await f.arrayBuffer();
  let hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",buf))).map(x=>x.toString(16).padStart(2,"0")).join("");
  // load ROM into editor as current base so previews show real modified state
  const b64=btoa(String.fromCharCode(...new Uint8Array(buf)));
  const r=await api("/api/rom/load",{rom:b64,name:f.name});
  status((r.is_original?"ROM originale chargée":"ROM modifiée chargée : "+f.name+" — l'aperçu affiche maintenant l'état réel de cette ROM"),"ok");
  render();
}catch(err){status(err.message,"error")}e.target.value=""};
for(let n of document.querySelectorAll("nav button"))n.onclick=()=>switchPage(n.dataset.page);
(async()=>{try{
  cat=await api("/api/catalog");project=fresh();
  try{const d=await api("/api/project/default"); if(d && d.project){project={...fresh(),...d.project}; status("Projet chargé automatiquement ("+(d.path||"spike_project.json")+") — les modifications sont affichées.","ok");}}
  catch(e){ console.warn("default project",e); }
  $("#sourceStatus").textContent="Source vérifiée · MMC3";counts();render();
}catch(e){main.textContent=e.message;status(e.message,"error")}})();
