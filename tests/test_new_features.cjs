const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
class Element{
 constructor(){this.children=[];this.hidden=false;this.disabled=false;this.textContent='';this.value='';this.dataset={};this.style={};this.classes=new Set();this.classList={add:x=>this.classes.add(x),toggle:(x,v)=>v?this.classes.add(x):this.classes.delete(x)};this.events={};this.width=1000;this.height=480;this.options=[];}
 append(...a){this.children.push(...a)}
 replaceChildren(...a){this.children=a;this.options=a;}
 add(o){this.options.push(o)}
 addEventListener(k,v){(this.events[k]??=[]).push(v)}
 setAttribute(){}
 getContext(){return new Proxy({},{get:()=>()=>{}});}
}
const project=process.argv[2]||path.resolve(__dirname,'..');
const p=fs.existsSync(path.join(project,'index.html'))?path.join(project,'index.html'):path.join(project,'app/src/main/assets/index.html');
const html=fs.readFileSync(p,'utf8');
const start=html.indexOf('// 200-word test:'),end=html.indexOf('// SHORT EXPRESSIONS —',start);assert(start>0&&end>start);
const ids=new Map(),$=k=>{if(!ids.has(k))ids.set(k,new Element());return ids.get(k)};
const source=$('sourceLang'),target=$('targetLang');source.value='en';target.value='es';source.options=[{value:'en'},{value:'es'}];
$('w200Level').value='0';let saved='',fail=false;
const context=vm.createContext({$,source,target,screen:'word200',translationMode:'online',console,document:{createElement:()=>new Element()},Option:function(t,v){this.text=t;this.value=v;},langName:x=>x,isEnglish:x=>x==='en',needsRoman:()=>false,distinctRoman:(a,b)=>a===b?'':b,getRomanization:async()=>'',wordTranslate:async(w,l)=>{if(fail)throw Error('network test');return {native:l+' '+w}},nativeStop(){},nativeSpeak(){},studyTranslate:async(t,f,l)=>({native:l+' '+t,roman:''}),detectScan:async()=> 'es',saveNew:t=>{saved=t},setTimeout:()=>0,addEventListener(){},confirm:()=>true,URL,URLSearchParams,window:null});
context.window=context;vm.runInContext(html.slice(start,end),context);const e=x=>vm.runInContext(x,context);
(async()=>{
 assert.equal(e('Object.values(w200Bank).every(b=>b.length===4&&b.every(l=>l.length===50))'),true);
 assert.equal(e('new Set(w200Bank.en.flat()).size'),200);
 for(let level=0;level<4;level++){
  $('w200Level').value=String(level);await e('w200Load()');assert.equal(e('w200.rows.length'),50);assert.equal($('w200Choices').children.length,4);
  for(let q=0;q<50;q++){
   const choices=$('w200Choices').children;assert.equal(new Set(choices.map(c=>c.textContent)).size,4);const chosen=choices.find(c=>c.dataset.correct===(q===0?'false':'true'));chosen.onclick();
   assert.equal(choices.filter(c=>c.classes.has('quizCorrect')).length,1);assert.equal(choices.filter(c=>c.disabled).length,4);
   if(q===0){assert.match($('w200Feedback').textContent,/Incorrect/);assert(chosen.classes.has('quizWrong'))}else assert.match($('w200Feedback').textContent,/Correct!/);
   $('w200Next').onclick();
  }
  assert.equal(e('w200.score'),49);assert.match($('w200Question').children[0].textContent,/49 \/ 50/);
 }
 source.value='es';target.value='en';$('w200Level').value='0';await e('w200Load()');assert.equal(e('w200.order[0].a.native'),'yo');assert.equal(e('w200.order[0].b.native'),'I');
 target.value='it';fail=true;await e('w200Load()');assert.equal($('w200Retry').hidden,false);fail=false;await e('w200Load(true)');assert.equal(e('w200.rows.filter(r=>r.a&&r.b).length'),50);
 assert.equal(e('poiData.length'),50);assert.equal(e('poiData.every(p=>p.sub.length>=2&&p.history&&p.food&&p.plan&&p.prep&&p.season)'),true);assert(e('poiLand.length')>100);e('poiWorldDraw()');assert.equal($('poiPins').children.length,50);e('poiChoose(0)');assert.match($('poiName').textContent,/Disneyland/);assert.match(e('poi.qa.at(-1)[1]'),/Lightning Lane/);assert($('poiLocal').children.length>1);
 const burj=e('poiData.findIndex(p=>p.name.includes("Burj Khalifa"))');
 $('poiMapMode').value='map';e('poiChoose('+burj+')');
 const tileLayer=$('poiLocal').children.find(x=>x.className==='poi-tiles');
 assert(tileLayer&&tileLayer.children.length>0);
 assert(tileLayer.children.every(x=>/^https:\/\/tile\.openstreetmap\.org\/\d+\/\d+\/\d+\.png$/.test(x.src)));
 const pins=$('poiLocal').children.filter(x=>x.className==='poi-localpin');
 assert.equal(pins.length,4);assert.equal(new Set(pins.map(x=>x.style.left+','+x.style.top)).size,4);
 for(const tile of tileLayer.children)tile.onerror();assert.match($('poiMapStatus').textContent,/unavailable/);
 $('poiMapMode').value='diagram';e('poiLocalMap()');assert(!$('poiLocal').children.some(x=>x.className==='poi-tiles'));
 $('poiMapMode').value='map';context.translationMode='offline';e('poiLocalMap()');assert(!$('poiLocal').children.some(x=>x.className==='poi-tiles'));context.translationMode='online';

 target.value='en';source.value='es';$('scanAuto').checked=true;e('lo.from="es";lo.to="en";lo.auto=true;lo.active=true;');await e('loProcess("Hola",lo.epoch)');await e('loProcess("Hola",lo.epoch)');assert.equal(e('lo.lines.length'),1);$('loPause').onclick();await e('loProcess("Adios",lo.epoch)');assert.equal(e('lo.lines.length'),1);$('loPause').onclick();await e('loProcess("Adios",lo.epoch)');assert.equal(e('lo.lines.length'),2);$('loStop').onclick();$('loSave').onclick();assert.match(saved,/Hola\nen Hola/);assert.match(saved,/Adios\nen Adios/);
 // Regression: all travel items include complete stored content, and images are JPEG data rather than external requests.
 assert.equal(e('poiData.reduce((n,p)=>n+p.sub.length,0)'),103);
 assert.equal(e('poiData.every((p,i)=>poiQa(p,i).every(pair=>pair.every(text=>poiLocalText(text,"zh-CN")&&poiLocalText(text,"zh-TW")))&&poiLocalText(p.history,"zh-CN")&&p.sub.every(s=>s.desc&&poiLocalText(s.desc,"zh-CN")))'),true);
 assert.equal(e('Object.keys(poiMedia).length'),118);
 assert.equal(e('Object.values(poiMedia).every(v=>v.startsWith("data:image/jpeg;base64,/9j/"))'),true);
 assert.equal(e('poiData.every(p=>poiPhotos[p.wiki]||poiExtra[p.name]||p.sub.some(s=>poiExtra[s.name]||poiPhotos[s.wiki]))'),true);
 source.value='zh-CN';target.value='en';e('poiChoose(0)');assert.equal(e('poi.rows[0].result.children.length'),2);
 assert.equal(e('poi.rows[0].result.children[0].children[1].children[0].children[2].className'),'poi-roman');
 assert.equal(e('poi.rows[0].result.children[1].children[1].children[0].children.length'),2);
 assert.equal(e('poi.rows[0].result.children[0].children[1].children[1].textContent'),'🔊 Listen to question');
 assert.match(e('poiLocalText("How should I prepare and book?","zh-CN").native'),/预订/);
 assert.equal(e('loQuality("ONE || EB al 1 NEY",48)'),false);
 assert.equal(e('loQuality("Ich bin heute zu Hause.",92)'),true);
 $('loClear').onclick();assert.equal(e('lo.lines.length'),0);assert.equal($('loSource').textContent,'');assert.equal($('loSave').disabled,true);
 // Pending translation must not prevent a second capture; clearing must discard any delayed result.
 let unblock;context.studyTranslate=()=>new Promise(r=>unblock=r);e('lo.active=true;lo.from="de";lo.to="en";lo.auto=false');
 e('loProcess("Guten Morgen",lo.epoch)');e('loProcess("Wie geht es dir?",lo.epoch)');assert.equal(e('lo.lines.length'),2);assert.equal(e('lo.lines[0].pending'),true);assert.equal(e('lo.lines[1].pending'),true);
 $('loClear').onclick();unblock({native:'Good morning',roman:''});await Promise.resolve();await Promise.resolve();assert.equal(e('lo.lines.length'),0);
  console.log('PASS',p,'200 words: all four levels and feedback, reverse pair, retry; 50 POIs and Disneyland guide; mocked OCR deduplication, pause/resume, stop, bilingual export.');
})().catch(e=>{console.error(e);process.exit(1)});
