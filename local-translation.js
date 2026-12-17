// On-device text translation. The app never submits text to a remote inference API here.
(() => {
  const MODEL_KEY = 'lf256-nllb-ready';
  const PAIR_KEY = 'lf256-browser-pairs';
  const sessions = new Map();
  const pendingPairs = new Map();
  let pairs = new Set();
  try { pairs = new Set(JSON.parse(localStorage.getItem(PAIR_KEY) || '[]')); } catch {}
  const pairKey = (f,t) => f + '>' + t;
  const browserCode = c => ({tl:'fil','zh-CN':'zh','zh-TW':'zh-Hant',no:'nb'}[c] || c);
  const supported = () => typeof globalThis.Translator?.create === 'function';
  const remember = () => localStorage.setItem(PAIR_KEY, JSON.stringify([...pairs]));
  const modelReady = () => localStorage.getItem(MODEL_KEY) === 'yes';
  const modelCodes = new Set('af sq am ar hy as az eu be bn bs bg my ca zh-CN zh-TW hr cs da nl en et tl fi fr gl ka de el gu ht ha he hi hu is id ga it ja jv kn kk km ko lo lv lt mk ms ml mr mn ne no fa pl pt pa ro ru sr si sk sl so es sw sv ta te th tr uk ur uz vi cy zu'.split(' '));
  let worker, sequence = 0, modelBusy = false;
  const jobs = new Map();
  function stopWorker(message) {
    worker?.terminate(); worker = null;
    for (const job of jobs.values()) { clearTimeout(job.timer); job.reject(Error(message)); }
    jobs.clear();
  }
  function workerCall(op, args={}, progress=()=>{}) {
    if (!worker) {
      worker = new Worker(new URL('./translation-worker.js?v=2514', location.href), {type:'module'});
      worker.onmessage = ({data:m}) => {
        const job = jobs.get(m.id); if (!job) return;
        if (m.type === 'progress') { job.progress(m.message); return; }
        clearTimeout(job.timer); jobs.delete(m.id);
        m.type === 'error' ? job.reject(Error(m.message)) : job.resolve(m.result);
      };
      worker.onerror = e => stopWorker(e.message || 'Local model worker could not start');
    }
    return new Promise((resolve,reject) => {
      const id = ++sequence;
      const timer = setTimeout(() => stopWorker('Local model timed out; try smaller text or restart the model'), op === 'prepare' ? 1800000 : 600000);
      jobs.set(id,{resolve,reject,progress,timer});
      worker.postMessage({id,op,...args});
    });
  }
  async function makeBrowser(f,t,explicit=false,progress=()=>{}) {
    if (!supported()) throw Error('Browser-native translation is not supported here. Try recent desktop Chrome or the multilingual model.');
    const key=pairKey(f,t);
    if (sessions.has(key)) return sessions.get(key);
    if (pendingPairs.has(key)) return pendingPairs.get(key);
    const options = {sourceLanguage:browserCode(f),targetLanguage:browserCode(t)};
    const job = (async () => {
      if (!explicit) {
        const available = await Translator.availability(options);
        if (available !== 'available' && !pairs.has(key)) throw Error('Download this browser language pair in Settings first');
        if (available === 'unavailable') throw Error('Browser language pair unavailable');
      }
      // Explicit creation begins synchronously from the Download button, while user activation is valid.
      const session = await Translator.create({...options,monitor(m) {
        m.addEventListener('downloadprogress',e=>progress('Browser pack: '+Math.round(e.loaded*100)+'%'));
      }});
      sessions.set(key,session);
      // Limit retained native translator objects; the browser maintains its downloaded packs.
      if (sessions.size > 8) {
        const oldest=sessions.keys().next().value;
        if(oldest!==key) { sessions.get(oldest)?.destroy?.(); sessions.delete(oldest); }
      }
      if(explicit) { pairs.add(key); remember(); }
      return session;
    })();
    pendingPairs.set(key,job);
    try { return await job; } finally { pendingPairs.delete(key); }
  }
  async function nativeTranslate(q,f,t) {
    const session = await makeBrowser(f,t);
    const chunks = globalThis.lfSplitText(q, 1200);
    const out = [];
    for(const chunk of chunks) {
      if(!chunk.trim()) continue;
      if (session.measureInputUsage && await session.measureInputUsage(chunk) > session.inputQuota) {
        for(const part of globalThis.lfSplitText(chunk,300)) if(part.trim()) out.push(await session.translate(part));
      } else out.push(await session.translate(chunk));
    }
    return out.join(' ');
  }
  async function translate(q,f,t) {
    const failures=[];
    try { return {native:await nativeTranslate(q,f,t),j:null,engine:'Browser language pack'}; }
    catch(e) { failures.push(e.message); }
    if(modelReady() && modelCodes.has(f) && modelCodes.has(t)) {
      try { return {native:await workerCall('translate',{q,f,t}),j:null,engine:'Multilingual model'}; }
      catch(e) { failures.push(e.message); }
    } else if(!modelReady()) failures.push('Multilingual model not prepared');
    else failures.push('Model does not support this pair');
    throw Error(failures.join('; ') + '. Open Settings → Offline translation to download a pack.');
  }
  globalThis.LFLocal = {
    supported, modelReady, modelCodes, pairs:()=>[...pairs],
    readyFor:(f,t)=>sessions.has(pairKey(f,t)) || pairs.has(pairKey(f,t)) || (modelReady() && modelCodes.has(f) && modelCodes.has(t)),
    async downloadPair(f,t,progress) {
      if(f===t) throw Error('Choose two different languages');
      const s=await makeBrowser(f,t,true,progress);
      return s;
    },
    forgetPairs() { for(const s of sessions.values()) s.destroy?.(); sessions.clear(); pairs.clear(); remember(); },
    async prepareModel(progress) {
      if(modelBusy) throw Error('Model preparation already running');
      modelBusy=true;
      try {
        // Best effort: make the browser less likely to evict the model.
        navigator.storage?.persist?.().catch(()=>{});
        if(navigator.serviceWorker) {
          const ready=await Promise.race([navigator.serviceWorker.ready,new Promise(r=>setTimeout(()=>r(null),8000))]);
          if(!ready) progress('Offline page cache unavailable; model may need internet after reload.');
          else if(!navigator.serviceWorker.controller) await new Promise(r=>{
            const done=()=>{navigator.serviceWorker.removeEventListener('controllerchange',done);r();};
            navigator.serviceWorker.addEventListener('controllerchange',done,{once:true});setTimeout(done,3000);
          });
        }
        const value=await workerCall('prepare',{},progress);
        localStorage.setItem(MODEL_KEY,'yes'); return value;
      } finally { modelBusy=false; }
    },
    async removeModel() {
      if(modelBusy) throw Error('Wait for the model download to finish');
      stopWorker('Local model removed');
      localStorage.removeItem(MODEL_KEY);
      if(globalThis.caches) await caches.delete('lf-nllb-256');
    },
    translate
  };
})();
