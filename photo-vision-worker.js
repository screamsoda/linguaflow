/* LinguaFlow local photo object recognition. Runs in a dedicated worker with no
   app/Android JavaScript bridge. Only public, pinned model resources are fetched; bundled copies are preferred.
   Images are passed as in-memory pixels, never sent in a network request. */
'use strict';
const CDN='https://cdn.jsdelivr.net/npm/';
const TF=CDN+'@tensorflow/tfjs@4.22.0/dist/tf.min.js';
const SSD=CDN+'@tensorflow-models/coco-ssd@2.2.2/dist/coco-ssd.min.js';
const WASM=CDN+'@tensorflow/tfjs-backend-wasm@4.22.0/dist/';
const MODEL='https://storage.googleapis.com/tfjs-models/savedmodel/ssdlite_mobilenet_v2/model.json';
const MODEL_ROOT=MODEL.slice(0,MODEL.lastIndexOf('/')+1);
const CACHE='linguaflow-photo-model-tf422-coco222-v1';
let assetBase='',model=null,backend='',busy=false,cacheWarning=false,cachePromise=null;
const wasmUrls=[];
const say=(id,status)=>self.postMessage({id,type:'status',status});
function allowed(url){return EXTRA_NAMES.some(n=>url===EXTRA_ROOT+n)||url===TF||url===SSD||url===WASM+'tf-backend-wasm.js'||/^tfjs-backend-wasm(?:-simd|-threaded-simd)?\.wasm$/.test(url.startsWith(WASM)?url.slice(WASM.length):'')||url.startsWith(MODEL_ROOT)&&/^[-_.a-zA-Z0-9]+$/.test(url.slice(MODEL_ROOT.length));}
async function cacheStore(){if(!cachePromise)cachePromise=(async()=>{try{return await caches.open(CACHE);}catch{cacheWarning=true;return null;}})();return cachePromise;}
async function resource(input,offline){
 const url=typeof input==='string'?input:input.url;
 if(!allowed(url))throw Error('Unexpected model resource.');
 const cache=await cacheStore();let response=null;
 if(cache)try{response=await cache.match(url);}catch{cacheWarning=true;}
 if(response?.ok)return response;
 // Fetch from this version's packaged static resources before contacting a CDN.
 // Image data is never included in resource requests.
 if(assetBase)try{
  response=await fetch(new URL(url.slice(url.lastIndexOf('/')+1),assetBase).href,{method:'GET',mode:'cors',credentials:'omit',redirect:'error'});
  if(!response.ok||/text\/html/i.test(response.headers.get('content-type')||''))response=null;
 }catch{response=null;}
 if(!response){
  if(offline||url.startsWith(EXTRA_ROOT))throw Error('Bundled or cached recognition model unavailable. Check installation or open the web version online once.');
  response=await fetch(url,{method:'GET',mode:'cors',credentials:'omit',redirect:'follow'});
 }
 if(!response.ok)throw Error('Photo model download failed (HTTP '+response.status+').');
 if(cache)try{await cache.put(url,response.clone());}catch{cacheWarning=true;}
 return response;
}
async function script(url,offline){const data=await (await resource(url,offline)).arrayBuffer(),blob=URL.createObjectURL(new Blob([data],{type:'application/javascript'}));try{importScripts(blob);}finally{URL.revokeObjectURL(blob);}}
async function init(id,offline){
 if(model)return;
 say(id,'Preparing object recognition engine…');
 if(!self.tf)await script(TF,offline);
 if(!self.cocoSsd)await script(SSD,offline);
 const tf=self.tf;
 // WASM is faster on many headsets. CPU is the fallback and requires no GPU.
 if(!backend){
  try{
   if(!tf.wasm)await script(WASM+'tf-backend-wasm.js',offline);
   const names=['tfjs-backend-wasm.wasm','tfjs-backend-wasm-simd.wasm','tfjs-backend-wasm-threaded-simd.wasm'];
   const paths={};
   for(const name of names){const bytes=await (await resource(WASM+name,offline)).arrayBuffer();const blob=URL.createObjectURL(new Blob([bytes],{type:'application/wasm'}));wasmUrls.push(blob);paths[name]=blob;}
   tf.wasm.setWasmPaths(paths);tf.wasm.setThreadsCount?.(1);
   if(!await tf.setBackend('wasm'))throw Error('WASM unavailable');
   await tf.ready();backend='wasm';
  }catch{await tf.setBackend('cpu');await tf.ready();backend='cpu';}
 }
 say(id,'Loading lightweight object model. Opening packaged model files…');
 const load=()=>self.cocoSsd.load({base:'lite_mobilenet_v2',modelUrl:tf.io.http(MODEL,{fetchFunc:(u)=>resource(u,offline),onProgress:p=>say(id,'Loading object model '+Math.round(p*100)+'%…')})});
 try{model=await load();}catch(error){if(backend==='cpu')throw error;await tf.setBackend('cpu');await tf.ready();backend='cpu';model=await load();}
}
// Optional compact ImageNet crop classifier and MoveNet posture estimator.
// These four bundled assets have no external-network fallback.
const EXTRA_ROOT='https://linguaflow.invalid/photo-extra/';
const EXTRA_NAMES=['extra-classifier.json','extra-classifier.bin','extra-labels.json','pose-model.json','movenet-lightning.bin'];
let classifier=null,extraLabels=null,poseModel=null;
const extraURL=n=>EXTRA_ROOT+n;
const clamp=(n,lo,hi)=>Math.min(hi,Math.max(lo,n));
function rect(x,y,w,h,W,H){
 const x1=clamp(Math.floor(x),0,W-1),y1=clamp(Math.floor(y),0,H-1),x2=clamp(Math.ceil(x+w),x1+1,W),y2=clamp(Math.ceil(y+h),y1+1,H);
 return [x1,y1,x2-x1,y2-y1];
}
function intersect(a,b){return Math.max(0,Math.min(a[0]+a[2],b[0]+b[2])-Math.max(a[0],b[0]))*Math.max(0,Math.min(a[1]+a[3],b[1]+b[3])-Math.max(a[1],b[1]));}
const area=r=>r[2]*r[3];
const iou=(a,b)=>intersect(a,b)/Math.max(1,area(a)+area(b)-intersect(a,b));
function cropTensor(tf,img,box,size,preserve){
 const [x,y,w,h]=box;
 const ratio=preserve?Math.min(size/w,size/h):1;
 const rw=preserve?Math.max(1,Math.round(w*ratio)):size,rh=preserve?Math.max(1,Math.round(h*ratio)):size;
 const px=Math.floor((size-rw)/2),py=Math.floor((size-rh)/2);
 const input=tf.tidy(()=>tf.pad(tf.image.resizeBilinear(img.slice([y,x,0],[h,w,3]),[rh,rw]),[[py,size-rh-py],[px,size-rw-px],[0,0]]));
 return {input,px,py,rw,rh};
}
async function initClassifier(id,offline){
 if(classifier&&extraLabels)return;
 say(id,'Loading the optional 1,000-label object classifier…');
 const tf=self.tf;
 const labels=await (await resource(extraURL('extra-labels.json'),offline)).json();
 if(!Array.isArray(labels)||labels.length!==1000||!labels.every(s=>typeof s==='string'&&s.length<180))throw Error('Invalid additional object labels.');
 const loaded=await tf.loadLayersModel(tf.io.http(extraURL('extra-classifier.json'),{fetchFunc:u=>resource(u,offline)}));
 if(loaded.outputs?.[0]?.shape?.at(-1)!==1000){loaded.dispose();throw Error('Unexpected object classifier output.');}
 extraLabels=labels;classifier=loaded;
}
const aliases={'pot':'flowerpot','mouse':'computer mouse','monitor':'computer monitor','crane':'crane','orange':'orange (fruit)','cellular telephone':'mobile phone','cell phone':'mobile phone','studio couch':'sofa','day bed':'sofa','jean':'jeans','sunglass':'sunglasses','sunglasses':'sunglasses','notebook':'laptop','toilet tissue':'toilet paper','mug':'mug','laptop':'laptop','space bar':'space bar','plate':'plate','television':'television','ballpoint':'ballpoint pen','digital watch':'digital watch','table lamp':'lamp','file':'filing cabinet','cash machine':'ATM','vacuum':'vacuum cleaner'};
function classLabel(idx){
 const raw=extraLabels[idx];if(!raw)return '';
 const first=raw.split(',')[0].trim();
 return aliases[first]||first;
}
async function classifyRegion(img,box,manual=false){
 const tf=self.tf;
 const c=cropTensor(tf,img,box,224,false);let output;
 try{
  output=tf.tidy(()=>classifier.predict(c.input.toFloat().div(127.5).sub(1).expandDims(0)));
  const a=await output.data();let first=-1,second=-1;
  for(let i=0;i<a.length;i++)if(Number.isFinite(a[i])){if(first<0||a[i]>a[first]){second=first;first=i;}else if(second<0||a[i]>a[second])second=i;}
  if(first<0||second<0||a[first]<(manual?.38:.60)||a[first]-a[second]<(manual?.09:.16))return null;
  const label=classLabel(first);
  if(!label||/^(?:web site|comic book|screen|envelope|menu|packet|crossword puzzle)$/i.test(label)&&!manual)return null;
  return {label,score:a[first],bbox:box,kind:'suggestion',classId:first};
 }finally{c.input.dispose();output?.dispose();}
}
function possibleTiles(w,h,objects,rgb){
 const tiles=[];
 const score=b=>{
  const coverage=Math.max(0,...objects.map(o=>intersect(b,o.bbox)/area(b)));
  let contrast=0,n=0;
  const [x,y,bw,bh]=b,step=Math.max(4,Math.floor(Math.min(bw,bh)/24));
  for(let yy=y;yy<y+bh-step;yy+=step)for(let xx=x;xx<x+bw-step;xx+=step){
   const i=(yy*w+xx)*3,j=i+step*3,k=i+step*w*3;
   contrast+=Math.abs(rgb[i]-rgb[j])+Math.abs(rgb[i+1]-rgb[j+1])+Math.abs(rgb[i+2]-rgb[j+2])+Math.abs(rgb[i]-rgb[k])+Math.abs(rgb[i+1]-rgb[k+1])+Math.abs(rgb[i+2]-rgb[k+2]);n+=6;
  }
  const texture=Math.min(1,(contrast/Math.max(1,n))/28);
  return (1-coverage)*.63+texture*.37;
 };
 for(const [cols,rows,fw,fh] of [[3,3,.42,.42],[4,2,.29,.64],[2,4,.64,.29]]){
  for(let j=0;j<rows;j++)for(let i=0;i<cols;i++){
   const b=rect(w*(1-fw)*i/(cols-1),h*(1-fh)*j/(rows-1),w*fw,h*fh,w,h);
   tiles.push({b,score:score(b)});
  }
 }
 if(!objects.length)tiles.push({b:[0,0,w,h],score:1.1});
 const chosen=[];
 for(const t of tiles.sort((a,b)=>b.score-a.score)){
  if(chosen.some(b=>iou(b,t.b)>.32))continue;
  chosen.push(t.b);if(chosen.length===5)break;
 }
 return chosen;
}
const equivalent=(a,b)=>{
 a=a.toLowerCase();b=b.toLowerCase();
 if(a===b)return true;
 const groups=[['couch','sofa','studio couch'],['cell phone','mobile phone','cellular telephone'],['potted plant','flowerpot','pot'],['tv','television','computer monitor'],['mouse','computer mouse'],['chair','folding chair','rocking chair'],['clock','digital clock','analog clock'],['orange','orange (fruit)'],['laptop','notebook'],['car','sports car','racer','cab','limousine'],['bicycle','mountain bike','tandem bicycle'],['dog','golden retriever','Labrador retriever'],['cup','mug','coffee mug']];
 return groups.some(g=>g.map(x=>x.toLowerCase()).includes(a)&&g.map(x=>x.toLowerCase()).includes(b));
};
function addSuggestion(found,s,base){
 if(!s)return;
 if(base.some(o=>equivalent(o.label,s.label)&&intersect(o.bbox,s.bbox)/Math.max(1,Math.min(area(o.bbox),area(s.bbox)))>.45))return;
 const existing=found.findIndex(o=>o.label===s.label&&iou(o.bbox,s.bbox)>.13);
 if(existing>=0){if(s.score>found[existing].score)found[existing]=s;return;}
 found.push(s);
}
async function initPose(id,offline){
 if(poseModel)return;
 say(id,'Loading the optional human posture model…');
 poseModel=await self.tf.loadGraphModel(self.tf.io.http(extraURL('pose-model.json'),{fetchFunc:u=>resource(u,offline)}));
}
async function personPose(img,box,W,H){
 const [x,y,w,h]=box,tf=self.tf,b=rect(x-w*.12,y-h*.10,w*1.24,h*1.20,W,H),c=cropTensor(tf,img,b,192,true);
 let input,out;
 try{
  input=tf.tidy(()=>c.input.toInt().expandDims(0));
  out=poseModel.execute(input);
  if(Array.isArray(out))throw Error('Unexpected posture output.');
  const data=await out.data();if(data.length!==51)throw Error('Unexpected posture output.');
  return Array.from({length:17},(_,i)=>({x:b[0]+(data[i*3+1]*192-c.px)/c.rw*b[2],y:b[1]+(data[i*3]*192-c.py)/c.rh*b[3],s:data[i*3+2]}));
 }finally{c.input.dispose();input?.dispose();if(Array.isArray(out))out.forEach(t=>t.dispose());else out?.dispose();}
}
function describePose(p,person,objects){
 const visible=(...ids)=>ids.every(i=>p[i]&&p[i].s>=.40&&Number.isFinite(p[i].x)&&Number.isFinite(p[i].y));
 const dist=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
 const angle=(a,b,c)=>{const ux=a.x-b.x,uy=a.y-b.y,vx=c.x-b.x,vy=c.y-b.y;return Math.acos(clamp((ux*vx+uy*vy)/Math.max(.001,Math.hypot(ux,uy)*Math.hypot(vx,vy)),-1,1))*180/Math.PI;};
 const near=(point,r,margin)=>point.x>=r[0]-margin&&point.x<=r[0]+r[2]+margin&&point.y>=r[1]-margin&&point.y<=r[1]+r[3]+margin;
 const box=person.bbox,scale=Math.max(box[2],box[3]),mid=(a,b)=>({x:(a.x+b.x)/2,y:(a.y+b.y)/2});
 const torso=visible(5,6,11,12)?{top:mid(p[5],p[6]),bottom:mid(p[11],p[12])}:null;
 const legs=[[11,13,15],[12,14,16]].filter(ids=>visible(...ids)&&dist(p[ids[0]],p[ids[1]])>scale*.07&&dist(p[ids[1]],p[ids[2]])>scale*.07);
 const upright=torso&&torso.bottom.y-torso.top.y>Math.abs(torso.bottom.x-torso.top.x)*.8;
 const codes=[];
 if(torso&&Math.abs(torso.bottom.x-torso.top.x)>Math.abs(torso.bottom.y-torso.top.y)*2&&legs.some(([hip,knee,ankle])=>Math.abs(p[ankle].x-p[hip].x)>Math.abs(p[ankle].y-p[hip].y)*1.3))codes.push('reclining');
 else if(upright&&legs.some(([hip,knee,ankle])=>angle(p[hip],p[knee],p[ankle])<132&&Math.abs(p[knee].x-p[hip].x)>dist(p[knee],p[hip])*.45&&p[ankle].y>p[knee].y+scale*.07))codes.push('sitting');
 else if(upright&&legs.length===2&&Math.abs(p[15].x-p[16].x)>scale*.24&&p[15].y>torso.bottom.y+scale*.18&&p[16].y>torso.bottom.y+scale*.18&&Math.min(...legs.map(([hip,knee,ankle])=>angle(p[hip],p[knee],p[ankle])))<155)codes.push('stride');
 else if(upright&&legs.length&&legs.every(([hip,knee,ankle])=>angle(p[hip],p[knee],p[ankle])>150&&p[ankle].y-p[hip].y>scale*.24))codes.push('standing');
 else if(torso&&legs.length&&torso.bottom.y>torso.top.y&&Math.abs(torso.bottom.x-torso.top.x)>(torso.bottom.y-torso.top.y)*.8&&legs.some(([hip,knee,ankle])=>p[ankle].y>p[hip].y+scale*.25))codes.push('bending');
 if([[5,9],[6,10]].some(([s,w])=>visible(s,w)&&p[w].y<p[s].y-scale*.11))codes.push('raisedHand');
 else if([[5,7,9],[6,8,10]].some(([s,e,w])=>visible(s,e,w)&&angle(p[s],p[e],p[w])>145&&Math.abs(p[w].x-p[s].x)>scale*.20&&Math.abs(p[w].y-p[s].y)<scale*.20))codes.push('reaching');
 // Object associations require a confident visible hand and close, small-object contact in the image.
 // A static image cannot establish movement, attention or intent; these are explicitly possible actions.
 const hands=[9,10].filter(i=>visible(i)).map(i=>p[i]),head=visible(0)?p[0]:null;
 const interactions={'book':'nearBook','cell phone':'nearPhone','cup':'nearCup','bottle':'nearCup','wine glass':'nearCup','laptop':'nearLaptop','keyboard':'nearLaptop','tennis racket':'nearRacket','sports ball':'nearBall','fork':'nearFood','spoon':'nearFood','sandwich':'nearFood','bicycle':'nearBike'};
 for(const o of objects.filter(o=>o.score>=.50&&interactions[o.label]&&o!==person).sort((a,b)=>b.score-a.score)){
  if(!hands.some(h=>near(h,o.bbox,Math.min(12,scale*.045))))continue;
  if(area(o.bbox)>area(box)*.7&&o.label!=='bicycle'&&o.label!=='laptop')continue;
  let code=interactions[o.label];
  if(code==='nearPhone'&&head&&hands.some(h=>dist(h,head)<scale*.23))code='phoneHead';
  if(code==='nearCup'&&head&&hands.some(h=>dist(h,head)<scale*.22))code='drinking';
  if(!codes.includes(code))codes.push(code);
  if(codes.length>=3)break;
 }
 return codes.slice(0,3);
}
async function detailBackend(fn){
 try{return await fn();}catch(e){
  if(backend!=='wasm'||!/kernel|backend|not implemented|unsupported op|wasm/i.test(String(e.message||e)))throw e;
  await self.tf.setBackend('cpu');await self.tf.ready();backend='cpu';
  return await fn();
 }
}
async function enhanced(id,img,w,h,base,offline,rgb){
 const started=Date.now(),budget=9000,actions=[],suggestions=[],warnings=[];
 const people=base.filter(o=>o.label==='person'&&o.score>=.48&&o.bbox[2]>=45&&o.bbox[3]>=70).sort((a,b)=>b.score-a.score).slice(0,2);
 if(people.length)try{
  await detailBackend(()=>initPose(id,offline));
  for(const person of people){
   if(Date.now()-started>budget)break;
   say(id,'Checking visible posture and possible actions…');
   const p=await detailBackend(()=>personPose(img,person.bbox,w,h)),codes=describePose(p,person,base);
   if(codes.length)actions.push({location:clamp(Math.floor((person.bbox[0]+person.bbox[2]/2)/w*3),0,2),codes});
  }
 }catch(e){warnings.push('Action analysis unavailable: '+String(e.message||e).slice(0,100));}
 try{
  await detailBackend(()=>initClassifier(id,offline));
  const tiles=possibleTiles(w,h,base,rgb);
  for(let i=0;i<tiles.length&&Date.now()-started<budget;i++){
   say(id,'Looking for additional objects ('+(i+1)+'/'+tiles.length+')…');
   addSuggestion(suggestions,await detailBackend(()=>classifyRegion(img,tiles[i])),base);
  }
 }catch(e){warnings.push('Additional object analysis unavailable: '+String(e.message||e).slice(0,100));}
 if(Date.now()-started>=budget)warnings.push('Detail time budget reached. Inspect other areas manually.');
 return {actions,suggestions,warnings};
}

self.onmessage=async ({data:m})=>{
 if(!m||!['prepare','detect','inspect'].includes(m.type)||busy)return;
 const id=m.id;busy=true;
 try{
  if(!assetBase&&typeof m.assetBase==='string'){const u=new URL(m.assetBase);if(['http:','https:'].includes(u.protocol)&&u.pathname.endsWith('/photo-model/'))assetBase=u.href;}
  await init(id,!!m.offline);
  if(m.type==='prepare'){self.postMessage({id,type:'ready',backend,cacheWarning});return;}
  const w=m.width,h=m.height;
  if(!Number.isInteger(w)||!Number.isInteger(h)||w<1||h<1||w>768||h>768||!(m.pixels instanceof ArrayBuffer)||m.pixels.byteLength!==w*h*4)throw Error('Invalid photo pixels.');
  say(id,'Identifying objects on your device…');
  const rgba=new Uint8ClampedArray(m.pixels),rgb=new Int32Array(w*h*3);
  for(let i=0,j=0;i<rgba.length;i+=4){rgb[j++]=rgba[i];rgb[j++]=rgba[i+1];rgb[j++]=rgba[i+2];}
  const tensor=self.tf.tensor3d(rgb,[h,w,3],'int32');
  try{
   if(m.type==='inspect'){
    await detailBackend(()=>initClassifier(id,!!m.offline));
    if(!Array.isArray(m.region)||m.region.length!==4||!m.region.every(Number.isFinite))throw Error('Invalid inspection area.');
    const [x,y,rw,rh]=m.region,box=rect(x*w,y*h,rw*w,rh*h,w,h);
    const suggestion=await detailBackend(()=>classifyRegion(tensor,box,true));
    self.postMessage({id,type:'inspection',width:w,height:h,objects:suggestion?[suggestion]:[],backend,cacheWarning});
   }else{
    const threshold=Math.max(.25,Math.min(.8,Number(m.threshold)||.5)),results=await model.detect(tensor,30,threshold);
    const objects=results.map(o=>({label:o.class,score:o.score,bbox:o.bbox}));
    if(m.enhanced){
     self.postMessage({id,type:'partial',width:w,height:h,objects,backend,cacheWarning});
     const detail=await enhanced(id,tensor,w,h,objects,!!m.offline,rgb);
     self.postMessage({id,type:'detail',width:w,height:h,...detail,backend,cacheWarning});
    }else self.postMessage({id,type:'result',width:w,height:h,objects,backend,cacheWarning});
   }
  }finally{tensor.dispose();}
 }catch(e){self.postMessage({id,type:'error',message:String(e?.message||e).slice(0,400)});}finally{busy=false;}
};
