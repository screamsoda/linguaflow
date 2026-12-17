/* Shared stoppable browser voice and server WAV fallback. No browser model packs. */
(function(root){
'use strict';
function createSpeechPlayer({strict,backend,done,boundary,progress=()=>{},env=root}){
 let active=null;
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
   if(base==='zh')return voices.find(v=>['cmn','cmn-cn','cmn-tw','zh','zh-cn','zh-tw'].includes(normalized(v))&&(wanted==='zh-tw'?['cmn-tw','zh-tw'].includes(normalized(v)):!['zh-tw','cmn-tw'].includes(normalized(v))));
   return voices.find(v=>normalized(v).split('-')[0]===base);
 }
 function chunks(text){
   const result=[];let i=0;
   while(i<text.length){
     let end=Math.min(text.length,i+175);
     if(end<text.length){
       const window=text.slice(i,end);let cut=Math.max(window.lastIndexOf(' '),window.lastIndexOf('।'),window.lastIndexOf('。'),window.lastIndexOf('.'),window.lastIndexOf('!'),window.lastIndexOf('?'));
       if(cut>80)end=i+cut+1;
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
   if(s.serverOnly||!v||!env.SpeechSynthesisUtterance){
     if(s.local){finish(s,false,'Matching on-device voice unavailable. Enable online speech or install a matching system voice.');return;}
     server(s,part);return;
   }
   let started=0,completed=false;
   const u=new env.SpeechSynthesisUtterance(part.text);
   s.utter=u;u.lang=v.lang;u.voice=v;u.rate=s.rate;
   function recover(message){
     if(completed||!current(s))return;completed=true;
     clearTimeout(s.timer);s.timer=null;
     u.onend=u.onerror=u.onstart=u.onboundary=null;s.utter=null;
     try{env.speechSynthesis.cancel();}catch{}
     if(s.local){finish(s,false,message);return;}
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
   progress('Using LinguaFlow server voice…');s.serverOnly=true;
   const abort=new AbortController();s.abort=abort;s.timer=setTimeout(()=>abort.abort(),65000);
   try{
     const r=await env.fetch(backend()+'/api/speech',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:part.text,language:s.lang,rate:s.rate}),signal:abort.signal,cache:'no-store'});
     if(!r.ok){let message='Server voice unavailable (HTTP '+r.status+')';try{message=(await r.json()).error||message;}catch{}throw Error(message);}
     const blob=await r.blob();
     if(!current(s))return;
     if(blob.size<1000||!blob.type.includes('audio/'))throw Error('Server voice returned no audio.');
     clearTimeout(s.timer);s.timer=null;s.abort=null;
     s.url=env.URL.createObjectURL(blob);
     const audio=new env.Audio(s.url);s.audio=audio;
     audio.onended=()=>{if(current(s)){s.index++;next(s);}};
     audio.onerror=()=>finish(s,false,'Server audio could not be played.');
     if(!s.paused)await audio.play();
   }catch(e){if(current(s))finish(s,false,e.name==='NotAllowedError'?'Playback blocked by browser. Click Listen again or allow audio playback.':('Speech could not play: '+e.message));}
 }
 function speak(text,lang,locale,rate,id){
   stop();
   const s={id,text,lang,locale,rate:Number(rate)||1,parts:chunks(String(text)),index:0,local:strict(),serverOnly:false,paused:false,finished:false};
   active=s;next(s);
 }
 function pause(){const s=active;if(!s)return;s.paused=true;if(s.audio)s.audio.pause();else if(s.utter)env.speechSynthesis.pause();}
 function resume(){const s=active;if(!s)return;s.paused=false;if(s.audio)s.audio.play().catch(e=>finish(s,false,e.message));else if(s.utter){env.speechSynthesis.resume();}else if(s.waiting)next(s);}
 return {speak,stop,pause,resume,chooseVoice};
}
root.LFSpeech={createSpeechPlayer};
if(typeof module!=='undefined')module.exports={createSpeechPlayer};
})(globalThis);
