/* Headless DOM adapter, not a browser: invoke actual app.js event handlers,
   send requests to real Flask test client, capture actual export blobs. */
const fs=require('fs'),vm=require('vm'),{spawnSync}=require('child_process'),assert=require('assert');
const out='build/reference_ui',source=process.argv[2];if(!source)throw Error('image path required');
const data='data:image/webp;base64,'+fs.readFileSync(source).toString('base64');
let downloaded={},responses={},urls=new Map(),uid=0;
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.style={};this.dataset={};this.classList={toggle(){},add(){},remove(){}};this._text='';this.width=512;this.height=240;}
 append(...n){this.children.push(...n)} replaceChildren(...n){this.children=n} set textContent(v){this._text=String(v);this.children=[]}get textContent(){return this._text+this.children.map(c=>c.textContent??'').join('')}get lastChild(){return this.children.at(-1)}
 getContext(){let a=this,empty=(w,h)=>({data:new Uint8ClampedArray(w*h*4)});return new Proxy({getImageData:(x,y,w,h)=>empty(w,h),createImageData:empty},{get(t,k){return t[k]||(()=>{})}})}
 click(){if(this.tag==='a'&&this.download){downloaded[this.download]=urls.get(this.href);return}return this.onclick?.()} showModal(){this.open=true}close(){this.open=false}
}
const ids=Object.fromEntries([...fs.readFileSync('web_editor/index.html','utf8').matchAll(/id="([^"]+)"/g)].map(x=>[x[1],new Element('div')]));
const nav=['home','teams','stages','screens','chr'].map(page=>{let e=new Element('button');e.dataset.page=page;return e});
const document={querySelector:s=>ids[s.slice(1)],querySelectorAll:s=>nav,createElement:t=>new Element(t),createTextNode:t=>{let n=new Element('text');n.textContent=t;return n}};
class Image{set src(v){this._src=v;queueMicrotask(()=>this.onload?.())}get src(){return this._src}}
class FileReader{readAsDataURL(f){this.result=f.data;queueMicrotask(()=>this.onload?.())}}
let bridge=out+'/bridge';
async function fetch(path,opts={}){const q={path,method:opts.method||'GET',body:opts.body?JSON.parse(opts.body):undefined};fs.writeFileSync(bridge+'/request.tmp',JSON.stringify(q));fs.renameSync(bridge+'/request.tmp',bridge+'/request.json');let end=Date.now()+100000;while(!fs.existsSync(bridge+'/response.json')){if(Date.now()>end)throw Error('Bridge timeout '+path);await new Promise(r=>setTimeout(r,15))}let j=JSON.parse(fs.readFileSync(bridge+'/response.json','utf8'));fs.unlinkSync(bridge+'/response.json');responses[path]=j;return {ok:j.status===200,statusText:String(j.status),json:async()=>j.data}}

const context=vm.createContext({document,Image,FileReader,fetch,Blob,Uint8Array,Uint8ClampedArray,atob,URL:{createObjectURL(b){let u='blob:'+ ++uid;urls.set(u,b);return u},revokeObjectURL(){}},setTimeout:()=>{},confirm:()=>true,console});
vm.runInContext(fs.readFileSync('web_editor/app.js','utf8'),context);
const tick=()=>new Promise(r=>setImmediate(r));const all=(e)=>[e,...e.children.flatMap(all)];
const get=(tag,text)=>{let e=all(ids.main).find(n=>n.tag===tag&&n.textContent===text);assert(e,tag+': '+text);return e};
const field=(text)=>{let e=get('label',text);let p=all(ids.main).find(n=>n.children.includes(e));return p.children[1]};
const toggle=(text,value)=>{let label=get('label',' '+text);let el=label.children[0];el.checked=value;el.onchange()};
const change=(text,value)=>{let el=field(text);el.value=value;el.onchange()};
const saveImage=(value,name)=>fs.writeFileSync(out+'/'+name,Buffer.from(value.split(',')[1],'base64'));
(async()=>{while(!ids.sourceStatus.textContent.includes("vérifiée"))await new Promise(r=>setTimeout(r,20));nav[2].click();let results=[];
 for(let stage of ['daytona','new_york','chicago','las_vegas','los_angeles','hawaii','us_navy','ussr','exercise']){
  ids.reset.click();await tick();change('Ressource',stage);await tick();change('Type d’image','panorama');
  let f=all(ids.main).find(n=>n.tag==='input'&&n.type==='file');f.files=[{name:'aaa.webp',data}];await f.onchange();await tick();
  if(stage==='los_angeles')toggle('Accorder le boîtier du pointage au décor (Los Angeles)',true);
  for(let method of stage==='los_angeles'?['pixel','smooth']:['pixel']){
   change('Rééchantillonnage',method);
   for(let stable of stage==='los_angeles'?[false,true]:[false]){
    toggle('Conserver les tuiles réécrites pendant le match (public animé)',stable);
    await get('button','Optimiser / prévisualiser / valider').click();
    let r=responses['/api/preview'];if(r.status!==200){console.log(stage,'REFUS',r.data.error);continue}
    assert(ids.footStatus.textContent.includes('compilée'));let m=r.data.report.panoramas[stage];let tag=stage+'_'+method+'_'+stable;
    results.push({tag,stage,method,stable,...m});console.log(tag,m.rmse_full,m.rmse_editable,m.palette.join(' '));
    saveImage(r.data.image,tag+'.png');saveImage(r.data.target,tag+'_target.png');
    ids.saveProject.click();fs.writeFileSync(out+'/'+tag+'.json',Buffer.from(await downloaded['spike_project.json'].arrayBuffer()));
   }
  }
 }
 fs.writeFileSync(out+'/results.json',JSON.stringify(results,null,2));
 // Prefer LA because the red casing is explicitly authorized; rank full-scene error.
 let best=results.filter(r=>r.stage==='los_angeles').sort((a,b)=>a.rmse_full-b.rmse_full)[0];assert(best);
 // Reload the actual exported project through the UI.
 let project=fs.readFileSync(out+'/'+best.tag+'.json','utf8');
 await ids.projectFile.onchange({target:{files:[{text:async()=>project}],value:''}});change('Ressource',best.stage);
 await get('button','Optimiser / prévisualiser / valider').click();
 await get('button','Tester le match dans FCEUX').click();let er=responses['/api/stage-emulator'];assert.equal(er.status,200,JSON.stringify(er.data));for(let [k,v] of Object.entries(er.data.captures))saveImage(v,'best_'+k+'.png');
 await ids.build.onclick();assert(ids.footStatus.textContent.includes('valide'));let b=responses['/api/compile'].data;assert.equal(b.report.patched_sha256,er.data.sha256);
 for(let [text,name] of [['Télécharger ROM .nes','super_spike_custom.nes'],['Télécharger patch IPS','super_spike_custom.ips'],['Rapport JSON','diff_report.json']]){
  all(ids.resultBody).find(n=>n.tag==='button'&&n.textContent===text).click();fs.writeFileSync(out+'/'+name,Buffer.from(await downloaded[name].arrayBuffer()))
 }
 fs.writeFileSync(out+'/best_project.json',project);fs.writeFileSync(out+'/best.json',JSON.stringify({best,score:er.data.score,sha:er.data.sha256},null,2));console.log('PASS',best.tag,er.data.score,er.data.sha256)
})().catch(e=>{console.error(e);process.exitCode=1})
