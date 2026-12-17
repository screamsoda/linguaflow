// Dependency-free controller test. Uses fake DOM, translation and speech callbacks.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const defaultHTML=fs.existsSync(path.join(__dirname,'../index.html'))?'../index.html':'../app/src/main/assets/index.html';
const file=process.argv[2]||path.join(__dirname,defaultHTML);
const html=fs.readFileSync(file,'utf8');
const block=html.slice(html.indexOf('// SHORT EXPRESSIONS —'),html.indexOf("let screen='home';",html.indexOf('// SHORT EXPRESSIONS —')));
assert.ok(block.length>10000);
assert.match(html,/data-screen="short"/);
assert.match(html,/\['shortPanel',next==='short'\]/);
assert.match(html,/if\(next==='short'\)shortLoad\(\)/);
assert.match(html,/if\(screen==='short'&&next!=='short'\)shortLeave\(\)/);
class Element{
 constructor(){this.children=[];this.hidden=false;this.disabled=false;this.textContent='';this.value='';this.attrs={};this.events={};this.classes=new Set();this.classList={add:x=>this.classes.add(x),remove:x=>this.classes.delete(x)};}
 append(...items){this.children.push(...items);}
 replaceChildren(...items){this.children=items;}
 setAttribute(k,v){this.attrs[k]=v;}
 removeAttribute(k){delete this.attrs[k];}
 addEventListener(k,v){(this.events[k]??=[]).push(v);}
}
const next=()=>new Promise(r=>setImmediate(r));
(async()=>{
 for(const platform of ['web','android']){
  const ids=new Map(),$=id=>{if(!ids.has(id))ids.set(id,new Element());return ids.get(id);};
  const calls=[],stats={stop:0,pause:0,resume:0},storage=new Map();
  $('shortSide').value='target';$('shortSpeed').value='1';
  const source=$('sourceLang'),target=$('targetLang');source.value='en';target.value='es';
  let active=null,failing=false,immediate=false,serverFallback=false;
  const context=vm.createContext({$,source,target,screen:'short',translationMode:'online',nativePending:new Map(),nativeSpeechId:0,
    setTimeout,clearTimeout,Map,Set,JSON,console,document:{createElement:()=>new Element()},
    localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)},
    langName:x=>x, isEnglish:x=>x==='en', needsRoman:(text,lang)=>['hi','ar'].includes(lang)&&!!text,
    distinctRoman:(t,r)=>t!==r?r:'',getRomanization:async(text,lang)=>['hi','ar'].includes(lang)?'roman '+lang:'',
    checkedTranslation:value=>{if(!value)throw Error('empty');return value;},
    wordTranslate:async(text,lang)=>{if(failing)throw Error('Mock service unavailable');return {native:lang+': '+text,roman:''};},
    nativeSpeak:(text,lang,rate,range)=>{calls.push({text,lang,rate});if(serverFallback)return Promise.resolve({ok:false,message:'Voice missing'});if(immediate)return Promise.resolve({ok:true});return new Promise(resolve=>active={resolve,range});},
    nativeStop:()=>{stats.stop++;if(active){active.resolve({ok:false,message:'stopped'});active=null;}},
    window:null
  });
  context.window=context;
  context.nativeSpeechResult=(id,ok,message)=>{const cb=context.nativePending.get(id);context.nativePending.delete(id);if(cb)cb(ok,message);};
  if(platform==='web')context.BrowserVoice={pause:()=>stats.pause++,resume:()=>stats.resume++};
  vm.runInContext(block,context);
  const evalx=x=>vm.runInContext(x,context);
  await evalx('shortLoad()');
  assert.equal(evalx('shortPhrases.length'),78);
  assert.equal(evalx('shortState.items.length'),78);
  assert.equal(evalx('Object.values(shortBank).every(a=>a.length===78)'),true);
  assert.equal(evalx('shortPhrases[76]'),"I’m hungry.");
  assert.equal(evalx('shortPhrases[77]'),"I’m thirsty.");
  assert.equal(evalx('shortState.items[0].target.value.native'),'Ya hemos estado allí antes.');
  assert.equal(evalx('shortState.items.every(x=>x.source.roman.hidden&&x.target.roman.hidden)'),true);
  assert.match($('shortLoadStatus').textContent,/78 of 78 expressions ready/);
  assert.equal($('shortRows').children.length,79);
  $('shortSide').value='both';$('shortSpeed').value='0.75';$('shortPlay').onclick();
  assert.deepEqual(calls[0],{text:'We have been there before.',lang:'en',rate:.75});
  active.resolve({ok:true});await next();assert.equal(calls[1].lang,'es');
  $('shortPause').onclick();assert.equal($('shortPause').textContent,'Resume');
  if(platform==='web')assert.equal(stats.pause,1);else assert.equal(stats.stop,1);
  $('shortPause').onclick();await next();
  if(platform==='web')assert.equal(stats.resume,1);else assert.equal(calls[2].lang,'es');
  $('shortStop').onclick();assert.equal($('shortStop').disabled,true);
  // Every destination expression is played once, in original order, at the selected speed.
  immediate=true;calls.length=0;$('shortSide').value='target';$('shortPlay').onclick();await next();
  assert.equal(calls.length,78);assert.equal(calls[77].text,'Tengo sed.');
  assert.ok(calls.every(x=>x.lang==='es'&&x.rate===.75));assert.match($('shortPlayStatus').textContent,/Finished playback/);
  // Both languages are played independently and script romanization is displayed.
  source.value='es';target.value='hi';await evalx('shortLoad()');
  assert.equal(evalx('shortState.items[0].source.value.native'),'Ya hemos estado allí antes.');
  assert.equal(evalx('shortState.items[0].target.value.roman'),'roman hi');
  assert.equal(evalx('shortState.items[0].target.roman.hidden'),false);
  // A failing provider marks unavailable rows, then retry recovers without removing good rows.
  failing=true;target.value='it';await evalx('shortLoad()');assert.equal($('shortRetry').hidden,false);
  assert.equal(evalx('shortState.items.filter(x=>x.target.error).length'),78);
  failing=false;await evalx('shortLoad(true)');assert.match($('shortLoadStatus').textContent,/78 of 78 expressions ready/);
  // Mobile: exercise server speech fallback, pause/resume, and stop callbacks.
  if(platform==='android'){
    serverFallback=true;
    context.AndroidVoice={
      shortSpeech:(text,lang,rate,id)=>{stats.id=id;calls.push({text,lang,rate,server:true});},
      shortSpeechStop:()=>{if(stats.id)context.nativeSpeechResult(stats.id,false,'stopped');},
      shortSpeechPause:()=>stats.pause++,shortSpeechResume:()=>stats.resume++,
    };
    $('strictSpeech').checked=false;
    evalx('shortState.items[0].source.button.onclick()');await next();
    assert.equal(calls.at(-1).server,true);$('shortPause').onclick();assert.equal(stats.pause,1);
    $('shortPause').onclick();assert.equal(stats.resume,1);$('shortStop').onclick();
    // Strict offline mode may not invoke the server.
    context.translationMode='offline';calls.length=0;
    evalx('shortState.items[0].source.button.onclick()');await next();
    assert.equal(calls.some(x=>x.server),false);
  }
  await evalx('shortLeave()');assert.equal(evalx('shortState.audio===null'),true);
  console.log('PASS '+platform+' short expressions: exact count, language selection, romanization, full playback and speed, pause/resume, stop, retry, offline behavior.');
 }
})().catch(e=>{console.error(e);process.exit(1);});
