// Quantized NLLB model; personal/non-commercial use (CC BY-NC 4.0).
// Pinned runtime; model inference runs in this dedicated worker.
const MODEL='Xenova/nllb-200-distilled-600M';
const mapping={
af:'afr_Latn',sq:'als_Latn',am:'amh_Ethi',ar:'arb_Arab',hy:'hye_Armn',as:'asm_Beng',az:'azj_Latn',eu:'eus_Latn',be:'bel_Cyrl',bn:'ben_Beng',bs:'bos_Latn',bg:'bul_Cyrl',my:'mya_Mymr',ca:'cat_Latn','zh-CN':'zho_Hans','zh-TW':'zho_Hant',hr:'hrv_Latn',cs:'ces_Latn',da:'dan_Latn',nl:'nld_Latn',en:'eng_Latn',et:'est_Latn',tl:'tgl_Latn',fi:'fin_Latn',fr:'fra_Latn',gl:'glg_Latn',ka:'kat_Geor',de:'deu_Latn',el:'ell_Grek',gu:'guj_Gujr',ht:'hat_Latn',ha:'hau_Latn',he:'heb_Hebr',hi:'hin_Deva',hu:'hun_Latn',is:'isl_Latn',id:'ind_Latn',ga:'gle_Latn',it:'ita_Latn',ja:'jpn_Jpan',jv:'jav_Latn',kn:'kan_Knda',kk:'kaz_Cyrl',km:'khm_Khmr',ko:'kor_Hang',lo:'lao_Laoo',lv:'lvs_Latn',lt:'lit_Latn',mk:'mkd_Cyrl',ms:'zsm_Latn',ml:'mal_Mlym',mr:'mar_Deva',mn:'khk_Cyrl',ne:'npi_Deva',no:'nob_Latn',fa:'pes_Arab',pl:'pol_Latn',pt:'por_Latn',pa:'pan_Guru',ro:'ron_Latn',ru:'rus_Cyrl',sr:'srp_Cyrl',si:'sin_Sinh',sk:'slk_Latn',sl:'slv_Latn',so:'som_Latn',es:'spa_Latn',sw:'swh_Latn',sv:'swe_Latn',ta:'tam_Taml',te:'tel_Telu',th:'tha_Thai',tr:'tur_Latn',uk:'ukr_Cyrl',ur:'urd_Arab',uz:'uzn_Latn',vi:'vie_Latn',cy:'cym_Latn',zu:'zul_Latn'};
let translator, queue=Promise.resolve();
const post=(id,type,value)=>self.postMessage({id,type,...(type==='result'?{result:value}:{message:value})});
async function load(id) {
  if (translator) return translator;
  post(id,'progress','Loading translation runtime…');
  const {pipeline,env}=await import('https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1');
  env.allowLocalModels=false;
  env.useBrowserCache=false;
  env.useCustomCache=true;
  env.customCache=await caches.open('lf-nllb-256');
  if(env.backends?.onnx?.wasm) {
    env.backends.onnx.wasm.numThreads=1;
    env.backends.onnx.wasm.proxy=false;
  }
  let last=0;
  translator=await pipeline('translation',MODEL,{device:'wasm',dtype:'q8',progress_callback:m=>{
    if(m.status==='progress' && Date.now()-last>300){last=Date.now();post(id,'progress',m.file+' · '+Math.round(m.progress||0)+'%');}
    else if(m.status==='done')post(id,'progress','Loaded '+m.file);
  }});
  return translator;
}
function segments(q) {
  const out=[];let buf='';
  for(const c of q){buf+=c;if(buf.length>=220 && /[\s.!?。！？।]/u.test(c) || buf.length>=320){
    out.push(buf);buf='';
  }}
  if(buf)out.push(buf);return out;
}
async function run(q,f,t,id) {
  if(!mapping[f]||!mapping[t]) throw Error('Unsupported local model language pair');
  const pipe=await load(id);const lines=[];
  for(const line of q.split(/\r?\n/)) {
    const parts=[];
    for(const chunk of segments(line)) {
      if(!chunk.trim())continue;
      const r=await pipe(chunk,{src_lang:mapping[f],tgt_lang:mapping[t],max_new_tokens:512});
      if(!r?.[0]?.translation_text?.trim())throw Error('Local model returned no translation');
      parts.push(r[0].translation_text.trim());
    }
    lines.push(parts.join(' '));
  }
  return lines.join('\n');
}
self.onmessage=({data:m})=>{
  queue=queue.then(async()=>{
    try {
      if(m.op==='prepare') {
        await load(m.id);
        post(m.id,'progress','Running a translation self-test…');
        post(m.id,'result',await run('The train departs at nine.','en','es',m.id));
      } else if(m.op==='translate') post(m.id,'result',await run(m.q,m.f,m.t,m.id));
      else throw Error('Unknown worker operation');
    } catch(e){post(m.id,'error',e.message||String(e));}
  });
};
