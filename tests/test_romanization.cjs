const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict'), path=require('node:path');
(async()=>{
 const file=process.argv[2]||path.join(__dirname,'..','index.html');
 const html=fs.readFileSync(file,'utf8');
 const code=html.slice(html.indexOf('function latinOnly('),html.indexOf('let sourcePlaying=false'));
 const calls=[];
 const box={window:{AndroidVoice:{romanize:(text,lang)=>{calls.push(lang);return lang==='zh-CN'?'nǐ hǎo':lang==='ru'?'privet':'';}}},translationMode:'offline',googleRetryAt:Infinity};
 box.AndroidVoice=box.window.AndroidVoice;
 vm.createContext(box);
 vm.runInContext("function isEnglish(l){return /^en/.test(l)} function needsRoman(t,l){return !isEnglish(l)&&!latinOnly(t)} function distinctRoman(t,r){return t===r?'':r} "+code,box);
 assert.equal(await box.getRomanization('Hello','en'),'');
 assert.equal(await box.getRomanization('hola','es'),'');
 assert.equal(await box.getRomanization('صباح الخير','ar'),'ṣabāḥ al-khayr');
 assert.equal(await box.getRomanization('مرحبا، كيف حالك؟','ar'),'marḥaban, kayfa ḥāluka / ḥāluki? (approx. pronunciation)');
 assert.match(await box.getRomanization('مَرْحَبًا','ar'),/^marḥaban/);
 assert.match(await box.getRomanization('اَلشَّمْسُ','ar'),/^ash-shamsu/);
 assert.match(await box.getRomanization('المدفع','ar'),/short vowels unwritten/);
 assert.match(await box.getRomanization('नमस्ते','hi'),/namaste/);
 if(file.includes('assets')){
  assert.match(await box.getRomanization('你好','zh-CN'),/nǐ hǎo/);
  assert.match(await box.getRomanization('привет','ru'),/privet/);
  assert.match(await box.getRomanization('নমস্কার','bn'),/nôm/);
  assert.ok(calls.includes('zh-CN'));
 }
 console.log('PASS script romanization, Latin omission and Arabic written/unwritten vowel handling',file);
})().catch(e=>{console.error(e);process.exit(1)});
