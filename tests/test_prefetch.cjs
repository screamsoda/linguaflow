const assert=require('node:assert/strict');
const {createSpeechPlayer}=require('../speech-playback');
const tick=()=>new Promise(r=>setImmediate(r));
(async()=>{
 let fetches=[],pending=[],finished=[],audio=[],strict=false;
 const env={URL:{createObjectURL:()=> 'blob:a',revokeObjectURL(){}},Audio:class{constructor(){audio.push(this)}play(){this.playing=true;return Promise.resolve()}pause(){this.playing=false}removeAttribute(){}},
 fetch:(url,opts)=>{fetches.push(JSON.parse(opts.body));return new Promise(resolve=>pending.push({resolve,signal:opts.signal}));}};
 const result=()=>({ok:true,headers:{get:k=>k==='X-LinguaFlow-Voice'?'Piper neural':null},blob:async()=>({size:2048,type:'audio/wav'})});
 const p=createSpeechPlayer({strict:()=>strict,backend:()=> 'https://mock',done:(...args)=>finished.push(args),boundary(){},env});
 p.prepare('مرحبا','ar');await tick();assert.equal(fetches.length,1);
 p.speak('مرحبا','ar','ar-SA',0.75,'prepared');await tick();assert.equal(fetches.length,1);
 pending.shift().resolve(result());await tick();assert.equal(audio.length,1);assert.equal(audio[0].playbackRate,0.75);audio[0].onended();assert.equal(finished.at(-1)[1],true);
 const sentence='هذه عبارة طويلة '.repeat(20);
 p.speak(sentence,'ar','ar-SA',1,'long');await tick();assert.equal(fetches.length,2);
 pending.shift().resolve(result());await tick();assert.equal(audio.length,2);assert.equal(fetches.length,3,'next speech chunk must begin preparing during playback');
 p.stop();assert.equal(pending[0].signal.aborted,true);pending.shift().resolve(result());await tick();assert.equal(audio.length,2);
 p.prepare('أهلا','ar');await tick();p.cancelPrepare();assert.equal(pending[0].signal.aborted,true);pending.shift().resolve(result());await tick();
 strict=true;let count=fetches.length;p.prepare('أهلا','ar');assert.equal(fetches.length,count);
 console.log('PASS prepared audio deduplication, next segment prefetch, playback speed, stop and strict mode');
})().catch(e=>{console.error(e);process.exit(1)});
