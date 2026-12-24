const fs=require('fs'),vm=require('vm'),assert=require('assert/strict'),path=require('path'),zlib=require('zlib');
const root=process.argv[2]||path.resolve(__dirname,'..');
const assets=fs.existsSync(path.join(root,'index.html'))?root:path.join(root,'app/src/main/assets');
const html=fs.readFileSync(path.join(assets,'index.html'),'utf8');
const start=html.indexOf('const lfSceneData='),end=html.indexOf('function navigate(next)',start);
assert(start>0&&end>start);
class E{constructor(){this.children=[];this.value='';this.textContent='';this.className='';this.style={};this.dataset={};this.checked=false;this.hidden=false;this.classList={toggle(){},contains(){return false;}};}append(...a){this.children.push(...a)}replaceChildren(...a){this.children=a}add(a){this.children.push(a)}setAttribute(k,v){this[k]=v}removeAttribute(k){delete this[k]}addEventListener(){}focus(){}}
const ids=new Map(),storage=new Map(),spoken=[];const $=k=>{if(!ids.has(k))ids.set(k,new E());return ids.get(k);};const el=(tag,text,parent)=>{const e=new E();e.textContent=text||'';parent?.append(e);return e;};
const source=$('sourceLang'),target=$('targetLang');source.value='en';target.value='es';$('lfPhotoAuto').checked=true;$('lfPhotoSpeed').value='0.75';
const ctx=vm.createContext({$,el,localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)},document:{querySelectorAll:()=>[],createElement:()=>new E(),addEventListener(){}},source,target,input:new E(),output:new E(),romanized:new E(),screen:'scene',window:null,navigator:{userAgent:'Android',onLine:true},translationMode:'auto',location:{href:'https://example.com/index.html'},Option:function(t,v){this.text=t;this.value=v},setTimeout:()=>1,clearTimeout(){},confirm:()=>true,addEventListener(){},URL,Blob,Event:function(){},isEnglish:x=>x==='en',needsRoman:(x,l)=>l==='ko',distinctRoman:(x,r)=>x===r?'':r,langName:x=>x,studyTranslate:async(t,f,l)=>({native:'번역',roman:'beonyeok'}),nativeStop(){},nativeSpeak:async(t,l,s)=>{spoken.push([t,l,s]);return {ok:true}},setStatus(){},console});
ctx.window=ctx;vm.runInContext(html.slice(start,end),ctx);const e=x=>vm.runInContext(x,ctx);
(async()=>{
 assert.equal(e('Object.keys(lfPhotoLexicon).length'),80);
 e('lfVisualSetMode("photo")');
 assert.equal($('lfPhotoPanel').hidden,false);assert.equal($('lfPresetPanel').hidden,true);
 e('lfPhotoObjects=lfPhotoNormalize({width:100,height:100,objects:[{label:"dog",score:.9,bbox:[-5,10,30,60]},{label:"cup",score:.8,bbox:[70,20,25,30]},{label:"dog",score:.7,bbox:[10,70,15,20]},{label:"bogus",score:.95,bbox:[20,20,30,30]},{label:"cat",score:.8,bbox:[0,0,-1,4]},{label:"cat",score:.1,bbox:[10,10,10,10]}]});lfPhotoCaption=lfPhotoDescription(lfPhotoObjects);lfPhotoDrawBoxes()');
 assert.equal(e('lfPhotoObjects.length'),3);assert.equal(e('lfPhotoObjects[0].x'),0);assert.equal($('lfPhotoLayer').children.length,3);assert.equal($('lfPhotoList').children.length,3);
 await e('lfPhotoChoose(0)');assert.deepEqual(spoken.at(-1),['perro','es',.75]);
 await e('lfPhotoChoose(-1,false)');const rows=$('lfPhotoResult').children;assert.match(rows[1].children[1].textContent,/dog \(2\)/);assert.match(rows[2].children[1].textContent,/perro \(2\)/);assert.match(rows[2].children[1].textContent,/A la derecha: taza/);
 target.value='ko';await e('lfPhotoChoose(0,false)');assert.equal($('lfPhotoResult').children.at(3).children[1].textContent,'번역');assert.equal($('lfPhotoResult').children.at(3).children[2].textContent,'beonyeok');
 e('lfPhotoBusy=true;lfPhotoRequest=99;lfPhotoMessage({id:98,type:"result",objects:[]})');assert.equal(e('lfPhotoObjects.length'),3);
 e('lfPhotoClear()');assert.equal(e('lfPhotoObjects.length'),0);assert.equal(e('lfPhotoCanvas'),null);assert.equal($('lfPhotoStage').hidden,true);
 // Smart pass renders confirmed detections while the detail model is running.
 target.value='es';e('lfPhotoBusy=true;lfPhotoRequest=120;lfPhotoMessage({id:120,type:"partial",width:100,height:100,objects:[{label:"person",score:.9,bbox:[60,5,38,90]}]})');
 assert.equal(e('lfPhotoBusy'),true);assert.equal(e('lfPhotoObjects.length'),1);
 e('lfPhotoMessage({id:120,type:"detail",width:100,height:100,suggestions:[{label:"lamp",classId:846,kind:"suggestion",score:.9,bbox:[5,5,30,60]},{label:"bad",classId:1001,kind:"suggestion",score:.8,bbox:[5,5,30,60]}],actions:[{location:2,codes:["sitting","invented"]}],warnings:[]})');
 assert.equal(e('lfPhotoBusy'),false);assert.equal(e('lfPhotoObjects.length'),2);assert.equal(e('lfPhotoObjects[1].kind'),'suggestion');assert.equal(e('lfPhotoActions[0].codes.length'),1);
 assert.match(e('lfPhotoCaption.en'),/Possible additional items: lamp/);assert.match(e('lfPhotoCaption.en'),/appears to be sitting/);assert.match(e('lfPhotoCaption.es'),/parece estar sentada/);
 await e('lfPhotoChoose(1,true)');assert.deepEqual(spoken.at(-1),['lámpara','es',.75]);assert.match($('lfPhotoResult').children[0].textContent,/Possible object/);
 e('lfPhotoClear()');assert.equal(e('lfPhotoActions.length'),0);assert.equal(e('lfPhotoDetailDone'),false);
 console.log('PASS photo UI: fast/partial/detail results, validated suggestion labels, bilingual action cues and speech, Romanization, stale results, Clear');
 const worker=fs.readFileSync(path.join(assets,'photo-vision-worker.js'),'utf8');
 assert.equal(e('lfPhotoWorkerSource'),worker);
 if(!process.argv.includes('--model'))return;
 // Actual public model + packaged weights, no internet. Force CPU to test the
 // universal fallback on Node; browser WASM and real cameras need device tests.
 const dir=path.join(assets,'photo-model'),tf=require(path.resolve(dir,'tf.min.js'));
 const coco={tf,console};vm.runInNewContext(fs.readFileSync(path.join(dir,'coco-ssd.min.js'),'utf8'),coco);
 const requests=[],messages=[],cached=new Map();
 const fetch=async u=>{requests.push(u);const url=new URL(u);assert.equal(url.origin,'https://example.com');assert(url.pathname.startsWith('/photo-model/'));return new Response(fs.readFileSync(path.join(dir,path.basename(url.pathname))));};
 const wc={tf,cocoSsd:coco.cocoSsd,console,URL,Blob,ArrayBuffer,Int32Array,Uint8ClampedArray,fetch,caches:{open:async()=>({match:async u=>cached.get(u)?.clone(),put:async(u,r)=>cached.set(u,r)})},importScripts:()=>{throw Error('WASM not used in Node test')},postMessage:m=>messages.push(m)};
 wc.self=wc;vm.createContext(wc);vm.runInContext(worker,wc);
 const [w,h]=[512,512],rgb=zlib.inflateSync(fs.readFileSync(path.join(__dirname,'photo-test-rgb.deflate'))),pixels=new Uint8ClampedArray(w*h*4);
 assert.equal(rgb.length,w*h*3);
 for(let i=0,j=0;i<rgb.length;i+=3,j+=4){pixels[j]=rgb[i];pixels[j+1]=rgb[i+1];pixels[j+2]=rgb[i+2];pixels[j+3]=255;}
 await wc.onmessage({data:{type:'detect',id:1,width:w,height:h,pixels:pixels.buffer,threshold:.5,offline:true,assetBase:'https://example.com/photo-model/'}});
 const result=messages.at(-1);assert.equal(result.type,'result',JSON.stringify(result));assert.equal(result.backend,'cpu');assert(result.objects.some(o=>o.label==='person'));assert(result.objects.some(o=>o.label==='couch'));assert(result.objects.some(o=>o.label==='potted plant'));const count=requests.length;assert(count>=6);
 await wc.onmessage({data:{type:'prepare',id:2,offline:true,assetBase:'https://example.com/photo-model/'}});assert.equal(messages.at(-1).type,'ready');assert.equal(count,requests.length);
 console.log('PASS actual bundled model',result.objects.map(o=>o.label+' '+Math.round(o.score*100)+'%').join(', '),'(offline,',count,'local resource requests, no remote requests)');
 assert(!requests.some(u=>u.includes('extra-classifier')||u.includes('pose-model')));
 const base={width:w,height:h,pixels:pixels.buffer,threshold:.5,offline:true,assetBase:'https://example.com/photo-model/'};
 const before=Date.now();
 await wc.onmessage({data:{...base,type:'detect',id:3,enhanced:true}});
 const detail=messages.at(-1);assert.equal(detail.type,'detail',JSON.stringify(detail));
 assert(messages.some(m=>m.id===3&&m.type==='partial'&&m.objects.some(o=>o.label==='person')));
 assert(detail.actions.some(a=>a.codes.includes('sitting')),JSON.stringify(detail));assert.equal(detail.warnings.length,0);
 assert(requests.some(u=>u.endsWith('extra-classifier.bin'))&&requests.some(u=>u.endsWith('movenet-lightning.bin')));
 await wc.onmessage({data:{...base,type:'inspect',id:4,region:[.42,.2,.22,.60]}});
 const lamp=messages.at(-1);assert.equal(lamp.type,'inspection');assert(lamp.objects.some(o=>o.label==='lamp'),JSON.stringify(lamp));
 await wc.onmessage({data:{...base,type:'inspect',id:5,region:[.90,.05,.10,.41]}});
 const shelves=messages.at(-1);assert.equal(shelves.type,'inspection');assert(shelves.objects.some(o=>o.label==='bookcase'),JSON.stringify(shelves));
 console.log('PASS actual expanded recognition, sitting pose, lamp, bookcase, local-only requests; enhanced+2 manual inspections: '+(Date.now()-before)+'ms on CPU');
})().catch(e=>{console.error(e);process.exit(1)});
