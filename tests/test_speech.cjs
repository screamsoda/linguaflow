const assert=require('node:assert/strict');
const {createSpeechPlayer}=require('../speech-playback.js');
const wait=()=>new Promise(r=>setImmediate(r));
(async()=>{
 const results=[], requests=[], audios=[], revoked=[], progress=[];
 let local=false,voices=[],fetchImpl,pref='auto',speaks=0;
 class Audio {
   constructor(url){this.url=url;this.paused=true;audios.push(this);}
   play(){this.paused=false;return Promise.resolve();}
   pause(){this.paused=true;}
   removeAttribute(){}
 }
 const synth={getVoices:()=>voices,cancel(){},pause(){},resume(){},speak(u){speaks++;u.onend?.();}};
 const env={speechSynthesis:synth,SpeechSynthesisUtterance:class{constructor(t){this.text=t;}},Audio,URL:{createObjectURL:()=> 'blob:fake',revokeObjectURL:u=>revoked.push(u)},fetch:(url,opts)=>{requests.push({url,opts});return fetchImpl(url,opts);}};
 const player=createSpeechPlayer({strict:()=>local,voicePreference:()=>pref,backend:()=> 'https://example.com',done:(...x)=>results.push(x),boundary(){},progress:x=>progress.push(x),env});
 const wav=(engine='MMS neural',rate='0.75')=>({ok:true,status:200,headers:{get:k=>k==='X-LinguaFlow-Voice'?engine:rate},blob:async()=>({size:2048,type:'audio/wav'})});
 fetchImpl=async()=>wav();
 // Natural server voice takes priority even when a local robotic voice exists.
 voices=[{lang:'mr-IN',localService:true}];
 player.speak('नमस्कार','mr','mr-IN',0.75,'1');await wait();
 assert.equal(speaks,0);assert.equal(requests.length,1);
 assert.equal(JSON.parse(requests[0].opts.body).voiceMode,'natural');
 assert.equal(JSON.parse(requests[0].opts.body).language,'mr');assert.equal(JSON.parse(requests[0].opts.body).rate,0.75);
 assert.equal(audios[0].playbackRate,0.75);
 assert.equal(audios[0].paused,false);
 player.pause();assert.equal(audios[0].paused,true);player.resume();assert.equal(audios[0].paused,false);
 audios[0].onended();assert.deepEqual(results.pop(),['1',true,'Finished speaking.']);
 for(const [lang,locale] of [['as','as-IN'],['bn','bn-IN'],['bg','bg-BG'],['tl','fil-PH'],['ar','ar-SA'],['vi','vi-VN'],['ta','ta-IN'],['gu','gu-IN'],['km','km-KH'],['de','de-DE'],['es','es-ES'],['hi','hi-IN'],['zh-CN','zh-CN'],['zh-TW','zh-TW']]){
   player.speak('Test speech',lang,locale,1,lang);await wait();
   assert.equal(JSON.parse(requests.at(-1).opts.body).voiceMode,'natural');
   player.stop();assert.equal(results.pop()[0],lang);
 }
 // Don't play unidentified older server voices.
 const count=audios.length;fetchImpl=async()=>wav('Basic eSpeak');
 player.speak('বাংলা','bn','bn-IN',1,'basic-refused');await wait();
 assert.equal(audios.length,count);assert.match(results.pop()[2],/did not identify a neural voice/);
 // Endpoint recovery when current server version is deployed.
 fetchImpl=async url=>url.endsWith('/api/speech')?{ok:false,status:404}:url.endsWith('/api/health')?{json:async()=>({version:'2.5.19'})}:wav();
 player.speak('नमस्कार पुन्हा','mr','mr-IN',1,'alias');await wait();
 assert.equal(requests.at(-1).url,'https://example.com/api/tts');
 player.stop();assert.equal(results.pop()[0],'alias');
 fetchImpl=async url=>url.endsWith('/api/speech')?{ok:false,status:404}:{json:async()=>({version:'2.5.8'})};
 player.speak('नमस्कार तिसऱ्यांदा','mr','mr-IN',1,'old');await wait();
 assert.match(results.pop()[2],/Render reports 2.5.8/);
 // Repeated natural audio is replayed without another fetch, with new speed.
 const saved=requests.length;player.speak('नमस्कार','mr','mr-IN',1.2,'cache');await wait();assert.equal(requests.length,saved);assert.equal(audios.at(-1).playbackRate,1.2);player.stop();assert.equal(results.pop()[0],'cache');
 // Other languages continue to use browser voice, falling back to basic speech.
 fetchImpl=async()=>wav('Basic eSpeak','1');voices=[{lang:'es-ES',localService:true}];
 player.speak('Bonjour','fr','fr-FR',1,'2');await wait();
 assert.equal(JSON.parse(requests.at(-1).opts.body).voiceMode,'basic');
 player.stop();assert.equal(results.pop()[0],'2');
 // Stop before a pending audio download finishes, and never speak stale audio.
 let pending;fetchImpl=()=>new Promise(resolve=>pending=resolve);voices=[];
 const previous=audios.length;
 player.speak('বাংলা','bn','bn-IN',1,'3');player.stop();
 pending(wav());await wait();assert.equal(audios.length,previous);assert.equal(results.pop()[0],'3');
 // Strict/offline and system preferences never contact online speech.
 local=true;const before=requests.length;player.speak('नमस्कार','mr','mr-IN',1,'4');assert.equal(requests.length,before);assert.equal(results.pop()[1],false);
 local=false;pref='system';player.speak('Kumusta','tl','fil-PH',1,'5');assert.equal(requests.length,before);assert.equal(results.pop()[1],false);
 assert.equal(player.chooseVoice('fil-PH',false),undefined);
 voices=[{lang:'tl-PH',localService:true}];assert.ok(player.chooseVoice('fil-PH',false));
 pref='fast';voices=[{lang:'vi-VN',localService:true}];fetchImpl=async()=>wav();player.speak('Xin chào','vi','vi-VN',1,'fast');await wait();assert.equal(JSON.parse(requests.at(-1).opts.body).voiceMode,'natural');player.stop();assert.equal(results.pop()[0],'fast');
 assert.ok(revoked.length>=2);assert.ok(progress.some(x=>x.includes('neural')));
 console.log('PASS all 15 neural routes, cache, fast mode, voice labeling, endpoint mismatch/recovery, speed, pause, stop, stale requests and offline isolation.');
})().catch(e=>{console.error(e);process.exitCode=1});
