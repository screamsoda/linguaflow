const vm = require('node:vm'), assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'../index.html'),'utf8');
const calls=[], nodes={}, values=new Map();
let mode='success', waitCount=0, localCalls=0, curatedCalls=0, onlineCount=0;
const response=(status,obj)=>({status,ok:status>=200&&status<300,headers:new Headers(),json:async()=>obj});
const ctx=vm.createContext({
 console,TextEncoder,URL,AbortSignal,setTimeout:r=>{r();},clearTimeout,Date,Map,Set,JSON,
 location:{hostname:'screamsoda.github.io',origin:'https://screamsoda.github.io',protocol:'https:',href:'https://screamsoda.github.io/linguaflow/'},
 localStorage:{getItem:k=>values.get(k)||null,setItem:(k,v)=>values.set(k,v),removeItem:k=>values.delete(k)},
 document:{addEventListener(){},getElementById:id=>nodes[id]??={textContent:''}},
 navigator:{}, window:null,
 LFLocal:{readyFor:()=>true,translate:async q=>{localCalls++;return {native:'local translation',j:null,engine:'Local'}}},
 fetch:async (url,opts)=>{
   calls.push({url,opts});const u=new URL(url);
   if(u.hostname==='translate.googleapis.com'&&mode==='fast')return response(200,[[['Bonjour à tous.','Hello everyone.']]]);
   if(u.pathname==='/api/online'){
     onlineCount++;
     const data=JSON.parse(opts.body);
     if(mode==='wait'&&waitCount++===0)return response(202,{code:'preparing',error:'preparing'});
     if(mode==='unsupported')return response(422,{code:'unsupported',error:'No server model'});
     if(mode==='fail')return response(503,{code:'unavailable',error:'Server unavailable'});
     return response(200,{translation:data.source==='en'?'El perro está durmiendo.':'The dog is sleeping.',engine:'LinguaFlow server (CTranslate2)',serverMs:124});
   }
   if(mode==='unsupported')return response(200,[[['Translated externally','text']]]);
   return response(429,{error:'Provider rate limited',retryAfter:900});
 }
});
ctx.window=ctx;
vm.runInContext(html.slice(html.indexOf('const DEFAULT_RENDER='),html.indexOf('</script>',html.indexOf('const DEFAULT_RENDER='))),ctx);
vm.runInContext(html.slice(html.indexOf('const providerCooldowns='),html.indexOf('const languages = [',html.indexOf('const providerCooldowns='))),ctx);
const run=q=>vm.runInContext(q,ctx);
(async()=>{
 assert.equal(run('backendBase()'),'https://linguaflow-nx3y.onrender.com');
 assert.equal(run('translationMode'),'online');
 const r=await run("providerTranslation('The dog is sleeping.','en','es')");
 assert.equal(r.native,'El perro está durmiendo.');assert.equal(r.serverMs,124);assert.ok(r.elapsedMs>=0);
 assert.equal(calls.length,1);assert.equal(new URL(calls[0].url).pathname,'/api/online');
 assert.equal(calls[0].opts.method,'POST');assert.equal(localCalls,0);
 // Automatic uses online first even if a local pack was previously prepared.
 run("translationMode='auto'");
 assert.equal((await run("providerTranslation('The train is late.','en','es')")).engine,'LinguaFlow server (CTranslate2)');
 assert.equal(localCalls,0);
 run("resetTranslationCache();translationMode='online'");mode='wait';waitCount=0;
 assert.equal((await run("providerTranslation('Another phrase.','en','es')")).native,'El perro está durmiendo.');
 assert.equal(waitCount,2);
 // Diagnostic bypasses predefined vocabulary and cache, uses server only.
 assert.equal((await run("serverOnlineTranslation('El perro está durmiendo.','es','en',true)")).native,'The dog is sleeping.');
 assert.equal(JSON.parse(calls.at(-1).opts.body).diagnostic,true);
 mode='unsupported';run("resetTranslationCache()");
 assert.equal((await run("providerTranslation('Another phrase','as','en')")).engine,'Google');
 mode='fail';run("resetTranslationCache();translationMode='online'");
 await assert.rejects(run("providerTranslation('Another phrase','en','es')"),/LinguaFlow server:.*External providers:/);
 assert.equal(localCalls,0);
 run("translationMode='auto'");
 assert.equal((await run("providerTranslation('Another phrase','en','es')")).engine,'Local');
 const before=calls.length;
 run("translationMode='offline'");
 assert.equal((await run("providerTranslation('Another phrase','en','es')")).engine,'Local');
 assert.equal(calls.length,before);
 // Local Devanagari fallback must not require a provider request.
 vm.runInContext(html.slice(html.indexOf('function devanagariRoman('),html.indexOf('async function getRomanization(')),ctx);
 assert.equal(run("devanagariRoman('नमस्कार')"),'namaskāra');
 assert.equal(run("devanagariRoman('मी घरी जात आहे.')"),'mī gharī jāta āhe.');
 assert.equal(run("devanagariRoman('कृपया १२')"),'kṛpayā 12');
 mode='fast';run("resetTranslationCache();translationMode='online'");
 const fast=await run("providerTranslation('Hello everyone.','en','fr',false,true)");
 assert.equal(fast.engine,'Direct browser Google');assert.equal(fast.native,'Bonjour à tous.');
 assert.equal(run("checkedTranslation('Je▁suis ici.','I am here.')"),'Je suis ici.');
 assert.throws(()=>run("checkedTranslation('Ì\u0088\u0098ì\u0083\u0089','Korean text')"),/corrupted/);
 console.log('PASS online-first, no-pack online, server preparation polling, direct diagnostic, fallback, offline isolation and default GitHub backend.');
})().catch(e=>{console.error(e);process.exitCode=1});
