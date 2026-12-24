const fs=require('fs'),vm=require('vm'),assert=require('assert/strict'),path=require('path');
const root=process.argv[2]||path.resolve(__dirname,'..');
const file=fs.existsSync(path.join(root,'index.html'))?path.join(root,'index.html'):path.join(root,'app/src/main/assets/index.html');
const html=fs.readFileSync(file,'utf8');
const start=html.indexOf('const lfSceneData='),end=html.indexOf('function navigate(next)',start);assert(start>0&&end>start);
class E{constructor(){this.children=[];this.value='';this.textContent='';this.className='';this.style={};this.dataset={};this.checked=false;this.open=false;this.classList={toggle(){},contains(){return false;}};}append(...a){this.children.push(...a)}replaceChildren(...a){this.children=a}add(a){this.children.push(a)}setAttribute(k,v){this[k]=v}removeAttribute(k){delete this[k]}addEventListener(){}focus(){}showModal(){this.open=true}close(){this.open=false}}
let ids=new Map(),storage=new Map(),spoken=[],shared=[],copied=[],lastStatus='',nativeCalls=0;
const $=k=>{if(!ids.has(k))ids.set(k,new E());return ids.get(k);};
const el=(tag,text,parent)=>{const e=new E();e.textContent=text||'';parent?.append(e);return e;};
const localStorage={getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)};
const make=()=>{ids=new Map();const source=$('sourceLang'),target=$('targetLang');source.value='en';target.value='es';$('lfSceneSpeed').value='1';let doc={querySelectorAll:()=>[],createElement:()=>new E(),addEventListener(){},body:new E()};const c=vm.createContext({$,el,localStorage,document:doc,source,target,input:new E(),output:new E(),romanized:new E(),screen:'notes',window:null,navigator:{userAgent:'Android'},Option:function(t,v){this.text=t;this.value=v},setTimeout:()=>1,clearTimeout(){},confirm:()=>true,addEventListener(){},URL,Blob,Event:function(){},isEnglish:x=>x==='en',needsRoman:(x,l)=>l==='ko',distinctRoman:(x,r)=>x===r?'':r,langName:x=>x,studyTranslate:async(t,f,l)=>{nativeCalls++;return {native:'번역',roman:'beonyeok'}},nativeStop(){},nativeSpeak:async(t,l)=>{spoken.push([t,l]);return {ok:true}},setStatus:t=>lastStatus=t,LinguaFlowFiles:{shareText:(t,k)=>shared.push([t,k]),copyText:t=>copied.push(t)},open(){},console});c.window=c;vm.runInContext(html.slice(start,end),c);return c;};
(async()=>{
 let c=make(),e=x=>vm.runInContext(x,c);e('lfNoteOpen()');
 $('lfNoteTitle').value='First';$('lfNoteBody').value='안녕하세요\nHello';$('lfNoteTag').value='Korean';$('lfNoteBody').oninput();$('lfNoteSave').onclick();assert.equal(e('lfNotes.length'),1);assert.match($('lfNoteStatus').textContent,/Saved/);
 const noteId=e('lfNoteId');c=make();e('lfNoteOpen()');assert.equal($('lfNoteBody').value,'안녕하세요\nHello');assert.equal(e('lfNoteId'),noteId);
 e('lfNoteImport("Bonjour\\nAu revoir","phrases.txt",true)');assert.equal(e('lfNotes.length'),3);assert.equal($('lfNoteBody').value,'Bonjour');
 e('lfNoteImport(JSON.stringify({format:"LinguaFlow notes",notes:[{title:"Saved",body:"Hola",tag:"Spanish"}]}),"backup.json",false)');assert.equal(e('lfNotes.length'),4);
 const before=e('lfNotes.length');e('lfNoteImport("{bad","backup.json",true)');assert.equal(e('lfNotes.length'),before);
 $('lfNoteShare').onclick();assert.equal($('lfSharePreview').value,'Hola');await e('lfShareTo("whatsapp")');assert.deepEqual(shared.at(-1),['Hola','whatsapp']);await e('lfShareCopy()');assert.equal(copied.at(-1),'Hola');$('lfShareClose').onclick();assert.equal($('lfShareDialog').open,false);
 $('lfNoteDelete').onclick();assert.equal(e('lfNotes.length'),3);
 c.screen='scene';e('lfSceneOpen()');assert.equal(e('lfSceneData.length'),12);assert.equal(e('lfSceneData.reduce((n,x)=>n+x.items.length,0)'),77);assert.equal($('lfScenePhoto').children.length,7);
 $('lfSceneAuto').checked=true;await e('lfSceneChoose(0)');assert.equal(e('lfSceneSelected'),0);assert.deepEqual(spoken.at(-1),['sofá','es']);assert.equal(nativeCalls,0);
 await e('lfSceneChoose(-1,false)');const desc=$('lfSceneResult').children;assert(desc[1].children.some(x=>x.textContent.includes('A woman is reading')));assert(desc[2].children.some(x=>x.textContent.includes('Una mujer')));
 c.target.value='ko';await e('lfSceneChoose(0,false)');assert.equal(nativeCalls,1);await e('lfSceneChoose(0,false)');assert.equal(nativeCalls,1);assert(e('lfSceneCache.size')>0);
 // Offline cache survives reload; local notes remain unchanged.
 c=make();c.screen='scene';c.target.value='ko';await e('lfSceneChoose(0,false)');assert.equal(nativeCalls,1);e('lfNoteOpen()');assert.equal(e('lfNotes.length'),3);
 console.log('PASS',file,'note persistence/edit/import/backup parsing/delete; native share payload and copy; 12 scenes / 77 hotspots; bilingual descriptions, speech and translation cache');
})().catch(e=>{console.error(e);process.exit(1)});
