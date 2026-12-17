const assert=require('node:assert/strict');
const {createSpeechPlayer}=require('../speech-playback.js');
const wait=()=>new Promise(r=>setImmediate(r));
(async()=>{
 const results=[], requests=[], audios=[], revoked=[];
 let local=false,voices=[],fetchImpl;
 class Audio {
   constructor(url){this.url=url;this.paused=true;audios.push(this);}
   play(){this.paused=false;return Promise.resolve();}
   pause(){this.paused=true;}
   removeAttribute(){}
 }
 const synth={getVoices:()=>voices,cancel(){},pause(){},resume(){},speak(u){u.onend?.();}};
 const env={speechSynthesis:synth,SpeechSynthesisUtterance:class{constructor(t){this.text=t;}},Audio,URL:{createObjectURL:()=> 'blob:fake',revokeObjectURL:u=>revoked.push(u)},fetch:(url,opts)=>{requests.push({url,opts});return fetchImpl(url,opts);}};
 const player=createSpeechPlayer({strict:()=>local,backend:()=> 'https://example.com',done:(...x)=>results.push(x),boundary(){},env});
 fetchImpl=async()=>({ok:true,blob:async()=>({size:2048,type:'audio/wav'})});
 player.speak('नमस्कार','mr','mr-IN',0.75,'1');await wait();
 assert.equal(requests.length,1);assert.equal(JSON.parse(requests[0].opts.body).language,'mr');assert.equal(JSON.parse(requests[0].opts.body).rate,0.75);
 assert.equal(audios[0].paused,false);
 player.pause();assert.equal(audios[0].paused,true);player.resume();assert.equal(audios[0].paused,false);
 audios[0].onended();assert.deepEqual(results.pop(),['1',true,'Finished speaking.']);
 // A browser voice returning immediate completion must use server fallback.
 voices=[{lang:'bg-BG',localService:true}];player.speak('Здравейте','bg','bg-BG',1,'2');await wait();assert.equal(requests.length,2);
 player.stop();assert.deepEqual(results.pop(),['2',false,'Playback stopped.']);assert.equal(audios[1].paused,true);
 // Stop before a pending audio download finishes, and never speak stale audio.
 let pending;fetchImpl=()=>new Promise(resolve=>pending=resolve);voices=[];
 player.speak('বাংলা','bn','bn-IN',1,'3');player.stop();
 pending({ok:true,blob:async()=>({size:2048,type:'audio/wav'})});await wait();assert.equal(audios.length,2);assert.equal(results.pop()[0],'3');
 // Offline mode must not contact the server.
 local=true;const before=requests.length;player.speak('नमस्कार','mr','mr-IN',1,'4');assert.equal(requests.length,before);assert.equal(results.pop()[1],false);
 assert.ok(revoked.length>=2);console.log('PASS shared speech fallback, premature native completion, pause/resume, stop/cancel, stale request and offline isolation.');
})().catch(e=>{console.error(e);process.exitCode=1});
