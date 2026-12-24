/* Shared stoppable neural, system and basic speech. No browser model packs. */
(function(root){
'use strict';
const NATURAL=new Set(['as','bn','mr','bg','tl','ar','vi','ta','gu','km','de','es','hi','zh-CN','zh-TW']);
const VERSION='2.5.19';
function createSpeechPlayer({strict,backend,done,boundary,progress=()=>{},voicePreference=()=> 'auto',env=root}){
 let active=null, prepared=null;
 const audioCache=new Map();let cacheBytes=0;
 const neuralMode=s=>s.mode==='natural'||(s.mode==='fast'&&NATURAL.has(s.lang));
 function cancelPrepare(){if(prepared){prepared.abort.abort();prepared=null;}}
 function stash(key,blob,engine){
   if(blob.size>4*1024*1024)return;
   const old=audioCache.get(key);if(old)cacheBytes-=old.blob.size;
   audioCache.delete(key);audioCache.set(key,{blob,engine,when:Date.now()});cacheBytes+=blob.size;
   while(cacheBytes>4*1024*1024||audioCache.size>32){const k=audioCache.keys().next().value;cacheBytes-=audioCache.get(k).blob.size;audioCache.delete(k);}
 }
 function preparePart(lang,part){
   if(strict()||!NATURAL.has(lang)||!['auto','fast'].includes(voicePreference())||!part?.text?.trim())return;
   let base;try{base=backend();}catch{return;}
   const key=JSON.stringify([base,lang,part.text]);
   const cached=audioCache.get(key);
   if(cached&&Date.now()-cached.when<300000||prepared?.key===key)return;
   if(cached){audioCache.delete(key);cacheBytes-=cached.blob.size;}
   cancelPrepare();
   const abort=new AbortController(),p={key,abort,promise:null};prepared=p;
   p.promise=(async()=>{
     const timer=setTimeout(()=>abort.abort(),105000);
     try{
       const r=await env.fetch(base+'/api/speech',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:part.text,language:lang,rate:1,voiceMode:'natural'}),signal:abort.signal,cache:'no-store'});
       if(!r.ok)return null;
       const engine=r.headers?.get('X-LinguaFlow-Voice')||'',blob=await r.blob();
       if(!engine.includes('neural')||blob.size<1000||!blob.type.includes('audio/')||abort.signal.aborted)return null;
       stash(key,blob,engine);return {blob,engine};
     }catch{return null;}finally{clearTimeout(timer);if(prepared===p)prepared=null;}
   })();
 }
 function prepare(text,lang){if(active)return;preparePart(lang,chunks(String(text),110)[0]);}
 function current(s){return active===s&&!s.finished;}
 function cleanup(s){
   clearTimeout(s.timer);s.timer=null;
   if(s.abort){s.abort.abort();s.abort=null;}
   if(s.audio){s.audio.onended=s.audio.onerror=null;s.audio.pause();s.audio.removeAttribute('src');s.audio=null;}
   if(s.url){env.URL.revokeObjectURL(s.url);s.url=null;}
   if(s.utter){s.utter.onstart=s.utter.onend=s.utter.onerror=s.utter.onboundary=null;s.utter=null;}
 }
 function finish(s,ok,message){
   if(!current(s))return;
   if(!ok)cancelPrepare();
   s.finished=true;active=null;cleanup(s);
   try{env.speechSynthesis?.cancel();}catch{}
   done(s.id,ok,message);
 }
 function stop(){if(active)finish(active,false,'Playback stopped.');else try{env.speechSynthesis?.cancel();}catch{}}
 function chooseVoice(lang,local){
   const wanted=lang.toLowerCase(),base=wanted.split('-')[0];
   const voices=(env.speechSynthesis?.getVoices?.()||[]).filter(v=>!local||v.localService);
   const normalized=v=>v.lang.toLowerCase().replace(/_/g,'-');
   const exact=voices.find(v=>normalized(v)===wanted);
   if(exact)return exact;
   if(base==='fil'||base==='tl')return voices.find(v=>['fil','tl'].includes(normalized(v).split('-')[0]));
   if(base==='zh')return voices.find(v=>['cmn','cmn-cn','cmn-tw','zh','zh-cn','zh-tw'].includes(normalized(v))&&(wanted==='zh-tw'?['cmn-tw','zh-tw'].includes(normalized(v)):!['zh-tw','cmn-tw'].includes(normalized(v))));
   return voices.find(v=>normalized(v).split('-')[0]===base);
 }
 function chunks(text,limit=175){
   const result=[];let i=0;
   while(i<text.length){
     let end=Math.min(text.length,i+limit);
     if(end<text.length){
       const window=text.slice(i,end);let cut=Math.max(window.lastIndexOf(' '),window.lastIndexOf('।'),window.lastIndexOf('。'),window.lastIndexOf('.'),window.lastIndexOf('!'),window.lastIndexOf('?'));
       if(cut>Math.floor(limit*0.45))end=i+cut+1;
       if(/[\uD800-\uDBFF]/.test(text[end-1]))end--;
     }
     result.push({text:text.slice(i,end),offset:i});i=end;
   }
   return result;
 }
 function next(s){
   if(!current(s))return;
   cleanup(s);
   if(s.paused){s.waiting=true;return;}
   s.waiting=false;
   if(s.index>=s.parts.length){finish(s,true,'Finished speaking.');return;}
   const part=s.parts[s.index],v=chooseVoice(s.locale,s.local);
   if(s.serverOnly||s.mode==='basic'||s.mode==='natural'||!v||!env.SpeechSynthesisUtterance){
     if(s.local||s.mode==='system'){finish(s,false,'Matching system voice unavailable. Select Natural / automatic in Settings or install a matching system voice.');return;}
     server(s,part);return;
   }
   progress('Using browser/system voice: '+(v.name||v.lang));
   let started=0,completed=false;
   const u=new env.SpeechSynthesisUtterance(part.text);
   s.utter=u;u.lang=v.lang;u.voice=v;u.rate=s.rate;
   function recover(message){
     if(completed||!current(s))return;completed=true;
     clearTimeout(s.timer);s.timer=null;
     u.onend=u.onerror=u.onstart=u.onboundary=null;s.utter=null;
     try{env.speechSynthesis.cancel();}catch{}
     if(s.local||s.mode==='system'){finish(s,false,message);return;}
     s.serverOnly=true;server(s,part);
   }
   s.timer=setTimeout(()=>{if(!s.paused)recover('Browser voice did not start.');},3500);
   u.onstart=()=>{if(!current(s))return;started=Date.now();clearTimeout(s.timer);s.timer=null;if(s.paused)env.speechSynthesis.pause();};
   u.onboundary=e=>{if(current(s))boundary(s.id,part.offset+(e.charIndex||0));};
   u.onerror=e=>recover('Browser voice failed: '+e.error);
   u.onend=()=>{
     if(completed||!current(s))return;
     if(!started||(Date.now()-started<120&&part.text.trim().length>1)){recover('Browser voice ended without audible playback.');return;}
     completed=true;s.index++;next(s);
   };
   try{env.speechSynthesis.speak(u);}catch(e){recover(e.message);}
 }
 async function server(s,part){
   if(!current(s))return;
   progress(neuralMode(s)?'Preparing natural neural speech on Render…':'Preparing basic server speech…');s.serverOnly=true;
   const abort=new AbortController();s.abort=abort;s.timer=setTimeout(()=>abort.abort(),105000);
   try{
     const base=backend();
     const voiceMode=neuralMode(s)?'natural':'basic';
     const requestStart=Date.now();
     const cacheKey=JSON.stringify([base,s.lang,part.text]);
     const pending=voiceMode==='natural'&&prepared?.key===cacheKey?prepared:null;
     if(pending){
       progress('Finishing prepared natural speech…');
       const ready=await pending.promise;
       if(!current(s))return;
       if(ready){await playBlob(s,ready.blob,ready.engine,s.rate,'prepared audio',Date.now()-requestStart);return;}
     }
     const cached=voiceMode==='natural'?audioCache.get(cacheKey):null;
     if(cached&&Date.now()-cached.when<300000){
       audioCache.delete(cacheKey);audioCache.set(cacheKey,cached);
       await playBlob(s,cached.blob,cached.engine,s.rate,'audio cache',Date.now()-requestStart);return;
     }
     if(cached){cacheBytes-=cached.blob.size;audioCache.delete(cacheKey);}
     const options={method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:part.text,language:s.lang,rate:s.rate,voiceMode}),signal:abort.signal,cache:'no-store'};
     let r=await env.fetch(base+'/api/speech',options);
     if(!current(s))return;
     if(r.status===404){
       const health=await env.fetch(base+'/api/health',{signal:abort.signal,cache:'no-store'}).then(x=>x.json()).catch(()=>null);
       if(!current(s))return;
       if(health?.version!==VERSION)throw Error('Speech endpoint version mismatch. Render reports '+(health?.version||'no version')+'. Deploy '+VERSION+' to Render and GitHub, then reload.');
       r=await env.fetch(base+'/api/tts',options);
       if(!current(s))return;
       if(r.status===404)throw Error('Speech endpoint missing on Render '+VERSION+'. Confirm server.py and neural_speech.py were uploaded.');
     }
     if(!r.ok){let message='Server voice unavailable (HTTP '+r.status+')';try{message=(await r.json()).error||message;}catch{}throw Error(message);}
     const engine=r.headers?.get('X-LinguaFlow-Voice')||'';
     if(voiceMode==='natural'&&!engine.includes('neural'))throw Error('The server did not identify a neural voice. Update Render to '+VERSION+'; basic speech was not played.');
     const playbackRate=Number(r.headers?.get('X-LinguaFlow-Playback-Rate')||1);
     const blob=await r.blob();
     if(!current(s))return;
     if(blob.size<1000||!blob.type.includes('audio/'))throw Error('Server voice returned no audio.');
     const state=r.headers?.get('X-LinguaFlow-Speech-State')||'';
     const load=r.headers?.get('X-LinguaFlow-Speech-Load-Ms');
     const inference=r.headers?.get('X-LinguaFlow-Speech-Infer-Ms');
     const detail=[state,load&&load!=='0'?'load '+(Number(load)/1000).toFixed(1)+' s':'',inference?'synthesis '+(Number(inference)/1000).toFixed(1)+' s':''].filter(Boolean).join(' · ');
     if(voiceMode==='natural')stash(cacheKey,blob,engine);
     await playBlob(s,blob,engine,playbackRate,detail,Date.now()-requestStart);
   }catch(e){if(current(s))finish(s,false,e.name==='NotAllowedError'?'Playback blocked by browser. Click Listen again or allow audio playback.':('Speech could not play: '+(e.name==='AbortError'?'Server speech timed out. Render may be waking up; try again.':e.message)));}
 }
 async function playBlob(s,blob,engine,rate,detail,elapsed){
   if(!current(s))return;
   clearTimeout(s.timer);s.timer=null;s.abort=null;
   s.url=env.URL.createObjectURL(blob);
   const audio=new env.Audio(s.url);s.audio=audio;
   audio.playbackRate=Number.isFinite(rate)&&rate>=0.5&&rate<=2?rate:1;
   audio.preservesPitch=true;
   progress('Playing '+(engine||'server voice')+' · '+s.lang+' · ready in '+(elapsed/1000).toFixed(1)+' s'+(detail?' · '+detail:''));
   audio.onended=()=>{if(current(s)){s.index++;next(s);}};
   audio.onerror=()=>finish(s,false,'Server audio could not be played.');
   if(!s.paused)await audio.play();
   if(current(s)&&neuralMode(s)&&s.parts[s.index+1])preparePart(s.lang,s.parts[s.index+1]);
 }
 function speak(text,lang,locale,rate,id){
   stop();
   const local=strict(),pref=voicePreference();
   const mode=local||pref==='system'?'system':pref==='basic'?'basic':pref==='fast'?'fast':NATURAL.has(lang)?'natural':'auto';
   const s={id,text,lang,locale,rate:Number(rate)||1,parts:chunks(String(text),(mode==='natural'||mode==='fast'&&NATURAL.has(lang))?110:175),index:0,local,mode,serverOnly:false,paused:false,finished:false};
   active=s;next(s);
 }
 function pause(){const s=active;if(!s)return;s.paused=true;if(s.audio)s.audio.pause();else if(s.utter)env.speechSynthesis.pause();}
 function resume(){const s=active;if(!s)return;s.paused=false;if(s.audio)s.audio.play().catch(e=>finish(s,false,e.message));else if(s.utter){env.speechSynthesis.resume();}else if(s.waiting)next(s);}
 return {speak,stop,pause,resume,chooseVoice,prepare,cancelPrepare};
}
root.LFSpeech={createSpeechPlayer};
if(typeof module!=='undefined')module.exports={createSpeechPlayer};
})(globalThis);
