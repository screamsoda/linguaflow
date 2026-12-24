// Network-first app shell, cache-first pinned translation runtime.
// Never cache /api/ requests or translation text.
const CACHE='linguaflow-shell-2521';
const scope=new URL(self.registration.scope);
const shell=['./','./index.html','./local-translation.js?v=2521','./translation-worker.js?v=2521','./speech-playback.js?v=2521'];
self.addEventListener('install',e=>e.waitUntil((async()=>{
  const cache=await caches.open(CACHE);
  await cache.addAll(shell.map(p=>new Request(new URL(p,scope),{cache:'reload'})));
  await self.skipWaiting();
})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{
  for(const key of await caches.keys())if(key.startsWith('linguaflow-shell-')&&key!==CACHE)await caches.delete(key);
  await self.clients.claim();
})()));
self.addEventListener('fetch',e=>{
  const u=new URL(e.request.url);
  if(e.request.method!=='GET'||u.pathname.startsWith(scope.pathname+'api/')||u.pathname===scope.pathname+'translate')return;
  const action=u.origin===scope.origin&&u.pathname.startsWith(scope.pathname)&&/\/actions\/[a-z-]+[.]gif$/.test(u.pathname);
  const local=u.origin===scope.origin && u.pathname.startsWith(scope.pathname) &&
    (e.request.mode==='navigate' || /\/(?:index\.html|translation-worker\.js|local-translation\.js|speech-playback\.js)$/.test(u.pathname));
  const runtime=u.origin==='https://cdn.jsdelivr.net' &&
    (u.pathname.startsWith('/npm/@huggingface/transformers@3.8.1') || u.pathname.startsWith('/npm/onnxruntime-web@'));
  if(!local&&!runtime&&!action)return;
  e.respondWith((async()=>{
    const cache=await caches.open(CACHE);
    if(runtime||action){const hit=await cache.match(e.request);if(hit)return hit;}
    try {
      const res=await fetch(e.request);
      if(res.ok)await cache.put(e.request,res.clone());
      return res;
    }catch(err){
      const hit=await cache.match(e.request);if(hit)return hit;
      if(e.request.mode==='navigate'){const page=await cache.match(new URL('./index.html',scope));if(page)return page;}
      throw err;
    }
  })());
});
