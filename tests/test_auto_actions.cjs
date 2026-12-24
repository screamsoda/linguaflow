const fs=require('fs'),vm=require('vm'),assert=require('assert/strict'),path=require('path');
const root=process.argv[2]||path.resolve(__dirname,'..');
const assets=fs.existsSync(path.join(root,'index.html'))?root:path.join(root,'app/src/main/assets');
const html=fs.readFileSync(path.join(assets,'index.html'),'utf8');
class E {
 constructor(){this.children=[];this.value='';this.textContent='';this.dataset={};this.checked=false;this.hidden=false;this.disabled=false;this.attrs={};this.classes=new Set();this.classList={add:k=>this.classes.add(k),remove:k=>this.classes.delete(k),contains:k=>this.classes.has(k)};}
 append(...items){this.children.push(...items)}replaceChildren(...items){this.children=items;}add(o){this.children.push(o);}addEventListener(){}setAttribute(k,v){this.attrs[k]=v;}getAttribute(k){return this[k]??this.attrs[k]??null;}removeAttribute(k){delete this[k];delete this.attrs[k];}
 querySelectorAll(){return this.children.flatMap(label=>label.children.filter(c=>c instanceof E));}
}
const ids=new Map(),$=id=>{if(!ids.has(id))ids.set(id,new E());return ids.get(id);};
const input=$('inputText'),source=$('sourceLang'),target=$('targetLang'),output=$('outputText'),romanized=$('romanizedText');
const requests=[],spoken=[];
source.value='en';target.value='es';
const languages=['en','es','fr','de','it','pt','ko','zh-CN','ja'].map(l=>[l,l]);
const ctx={screen:'translate',input,source,target,output,romanized,$,console,window:null,targetPlaying:false,setTimeout,clearTimeout,localStorage:{getItem:()=>null},BrowserVoice:{cancelPrepare(){},prepare(){}},setStatus:(x)=>ctx.status=x,resetTargetRoman(){},resetSinglePractice(){ctx.singleTranslationLang='';},refreshSinglePractice(){},updateRomanization(){},stopSpeech(){ctx.targetPlaying=false;},timingLabel:()=>'',providerTranslation:(q,f,t)=>new Promise((resolve,reject)=>requests.push({q,f,t,resolve,reject})),speak:()=>spoken.push([output.textContent,target.value]),document:{createElement:()=>new E(),createTextNode:t=>t},languages,langName:l=>l,selected:new Set(['es','fr','de','it','pt']),Option:function(t,v){this.text=t;this.value=v;},el:(tag,text,parent)=>{const e=new E();e.textContent=text;parent?.append(e);return e;},lfVisualMode:'actions',lfSceneTranslate:async(w,l)=>({native:w[l]||w.en,roman:''}),needsRoman:(t,l)=>l==='zh-CN'||l==='ko',distinctRoman:(t,r)=>t===r?'':r,getRomanization:async()=> 'roman',nativeSpeak:async(t,l,s)=>{spoken.push([t,l,s]);return {ok:true}},nativeStop(){},requestAnimationFrame:fn=>fn()};
ctx.window=ctx;vm.createContext(ctx);
const e=s=>vm.runInContext(s,ctx);
const start=html.indexOf('let singleAutoToken='),end=html.indexOf('// ',html.indexOf("$('autoRetryBtn').onclick",start));
assert(start>=0&&end>start);e(html.slice(start,end));
const tick=()=>new Promise(r=>setTimeout(r,12));
(async()=>{
 assert(!html.includes('id="translateBtn"'));assert(html.includes('Speak Translation'));assert(html.includes('Up to six destinations'));
 input.value='Hello';e('singleAutoSchedule(0)');await tick();assert.equal(requests.length,1);assert.equal($('speakTranslateBtn').disabled,true);
 target.value='fr';e('singleAutoSchedule(0)');await tick();assert.equal(requests.length,2);
 requests[1].resolve({native:'Bonjour'});await tick();assert.equal(output.textContent,'Bonjour');assert.equal($('speakTranslateBtn').disabled,false);
 requests[0].resolve({native:'Hola'});await tick();assert.equal(output.textContent,'Bonjour');
 assert(e('singleAutoCanSpeak()'));$('speakTranslateBtn').onclick();assert.deepEqual(spoken.at(-1),['Bonjour','fr']);
 source.value='de';e('singleAutoSchedule(0)');await tick();assert.deepEqual([requests[2].f,requests[2].t],['de','fr']);
 requests[2].reject(Error('offline'));await tick();assert.equal($('autoRetryBtn').hidden,false);assert.equal($('speakTranslateBtn').disabled,true);
 $('autoRetryBtn').onclick();await tick();assert.equal(requests.length,4);
 input.value='neuer Text';e('singleAutoSchedule(0)');await tick();assert.equal(requests.length,5);
 input.value='';e('singleAutoSchedule(0)');requests[4].resolve({native:'Texte'});requests[3].resolve({native:'Ancien'});await tick();assert(output.classList.contains('placeholder'));assert.equal($('speakTranslateBtn').disabled,true);
 input.value='x';source.value=target.value='en';e('singleAutoSchedule(0)');await tick();assert.equal(output.textContent,'x');assert.equal(requests.length,5);
 input.value='a';target.value='es';e('singleAutoSchedule(0)');await tick();ctx.screen='home';e('singleAutoLeave()');requests[5].resolve({native:'b'});await tick();assert(output.classList.contains('placeholder'));
 // The selection UI enforces six and permits changing any selected language.
 const ms=html.indexOf("function refresh(){ $('multiToggle')"),me=html.indexOf('async function translateOne',ms);assert(ms>0&&me>ms);e(html.slice(ms,me));
 const checks=$('multiChecks').querySelectorAll();const ko=checks.find(k=>k.value==='ko');ko.checked=true;ko.onchange();assert.equal(ctx.selected.size,6);assert(checks.filter(k=>!k.checked).every(k=>k.disabled));
 const fr=checks.find(k=>k.value==='fr');fr.checked=false;fr.onchange();assert.equal(ctx.selected.size,5);assert(checks.filter(k=>!k.checked).every(k=>!k.disabled));
 // Real GIF files and shared action UI logic.
 const as=html.indexOf('const lfActions='),ae=html.indexOf("$('swapBtn').addEventListener('click',()=>{if(lfActionActive())lfActionShow(false,false);});",as);
 assert(as>0&&ae>as);e(html.slice(as,ae+"$('swapBtn').addEventListener('click',()=>{if(lfActionActive())lfActionShow(false,false);});".length));
 assert.equal(e('lfActions.length'),24);
 for(const a of e('lfActions')){const gif=fs.readFileSync(path.join(assets,'actions',a.id+'.gif'));assert.equal(gif.subarray(0,6).toString(),'GIF89a');assert(gif.length>5000);assert.equal(Object.keys(a.words).length,12);}
 ctx.screen='scene';source.value='en';target.value='es';$('lfActionCategory').value='All actions';$('lfActionAuto').checked=true;$('lfActionSpeed').value='0.75';
 await e('lfActionShow(true,true)');assert.equal($('lfActionCount').textContent,'1 / 24');assert.equal($('lfActionGif').src,'actions/throw.gif');assert.deepEqual(spoken.at(-1),['lanzar','es',.75]);
 $('lfActionCategory').value='Feelings';await e('lfActionShow(false,true)');assert.equal($('lfActionGif').src,'actions/get-angry.gif');assert.equal($('lfActionCount').textContent,'1 / 3');
 target.value='zh-CN';await e('lfActionShow(false,false)');assert.equal($('lfActionResult').children[1].children[1].textContent,'生气');assert.equal($('lfActionResult').children[1].children[2].textContent,'shēng qì');
 e('lfActionLeave()');assert.equal($('lfActionGif').src,undefined);
 console.log('PASS',root,'auto translation, language changes, stale reply, failure/retry, clear, same language, navigation, max six, all animation assets, action labels, voice, romanization, release image');
})().catch(err=>{console.error(err);process.exit(1)});
