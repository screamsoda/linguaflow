"""Offline regression suite: mocked inference and blocked providers, real HTTP server."""
import sys, unittest, threading, json, tempfile, zipfile, urllib.request, urllib.error
from pathlib import Path
from unittest.mock import patch, MagicMock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server, server_models as m

class Tests(unittest.TestCase):
    def setUp(self):
        server.MODEL_CACHE.clear()
        server.CACHE.clear()
        server.COOLDOWN.clear()
        self.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start()
        self.base='http://127.0.0.1:'+str(self.http.server_port)
    def tearDown(self):
        self.http.shutdown();self.http.server_close()
    def request(self,path,body=None,origin='https://screamsoda.github.io',method=None):
        headers={'Origin':origin}
        if body is not None:headers['Content-Type']='application/json';body=json.dumps(body).encode()
        req=urllib.request.Request(self.base+path,data=body,headers=headers,method=method)
        try:r=urllib.request.urlopen(req,timeout=10)
        except urllib.error.HTTPError as e:r=e
        with r:
            data=r.read()
            return r.status,json.loads(data) if data and r.headers.get_content_type()=='application/json' else data,dict(r.headers)
    def online(self,q='The dog is sleeping.',f='en',t='es',**kw):
        return self.request('/api/online',{'text':q,'source':f,'target':t,**kw})
    def test_health_diagnostics_and_cors(self):
        status,obj,_=self.request('/api/health')
        self.assertEqual((status,obj['version']),(200,'2.5.17'))
        self.assertEqual(self.request('/api/diagnostics')[1]['serverEngine']['directDirections'],len(m.MANIFEST))
        self.assertEqual(self.request('/api/online',method='OPTIONS')[0],204)
        self.assertEqual(self.request('/api/online',method='OPTIONS',origin='https://other.example')[0],403)
    def test_online_independent_of_provider(self):
        with patch.object(m,'translate',return_value='El perro está durmiendo.') as infer,patch.object(server,'build_opener',side_effect=AssertionError('External provider should not run')):
            a=self.online();b=self.online();c=self.online(diagnostic=True)
            self.assertEqual(a[1]['engine'],'LinguaFlow server (CTranslate2)')
            self.assertEqual(a[1]['translation'],'El perro está durmiendo.')
            self.assertEqual(a[2]['Access-Control-Allow-Origin'],'https://screamsoda.github.io')
            self.assertTrue(b[1]['cached'])
            self.assertEqual(b[1]['serverMs'],0)
            self.assertGreaterEqual(a[1]['serverMs'],0)
            self.assertEqual(c[0],200)
            self.assertEqual(infer.call_count,2)
    def test_prepare_busy_unsupported(self):
        for code,expected in [('preparing',202),('busy',503),('unsupported',422),('unavailable',503)]:
            with self.subTest(code=code),patch.object(m,'translate',side_effect=m.ModelError('mock',code)):
                status,res,_=self.online()
                self.assertEqual((status,res['code']),(expected,code))
    def test_auxiliary(self):
        with patch.object(server.speech_synth,'synthesize',return_value=b'RIFF'+b'0'*1200) as voice:
            status,body,headers=self.request('/api/speech',{'text':'নমস্কার','language':'bn','rate':0.75,'voiceMode':'basic'})
            self.assertEqual(status,200);self.assertEqual(body[:4],b'RIFF')
            self.assertEqual(headers['Content-Type'],'audio/wav');voice.assert_called_once_with('নমস্কার','bn',0.75)
        with patch.object(server.romanize_server,'romanize',return_value='nǐ hǎo'):
            self.assertEqual(self.request('/api/romanize',{'text':'你好','language':'zh-CN'})[1]['romanization'],'nǐ hǎo')
        self.assertEqual(self.request('/api/speech',{'text':'x','language':'bad'})[0],400)
        self.assertEqual(self.request('/api/speech',{'text':'x','language':'mr'},origin='https://bad.example')[0],403)
    def test_neural_speech(self):
        import neural_speech as n
        voice=b'RIFF'+b'0'*1200
        with patch.object(n,'synthesize',return_value=voice) as synth,patch.object(server.speech_synth,'synthesize',side_effect=AssertionError('No silent basic fallback')):
            for lang in n.VOICES:
                with self.subTest(lang=lang):
                    status,wav,headers=self.request('/api/speech',{'text':n.VOICES[lang][4],'language':lang,'rate':0.75})
                    self.assertEqual((status,wav),(200,voice))
                    self.assertIn('neural',headers['X-LinguaFlow-Voice'])
                    self.assertEqual(headers['X-LinguaFlow-Playback-Rate'],'0.75')
                    self.assertIn('X-LinguaFlow-Voice',headers['Access-Control-Expose-Headers'])
            self.assertEqual(self.request('/api/tts',{'text':'नमस्कार','language':'mr','voiceMode':'natural'})[0],200)
            self.assertEqual(self.request('/api/speech',{'text':'你好嗎','language':'zh-TW','voiceMode':'natural'})[0],200)
            self.assertEqual(synth.call_count,len(n.VOICES)+2)
            self.assertEqual(self.request('/api/speech',{'text':'hello','language':'en','voiceMode':'bad'})[0],400)
        with patch.object(n,'synthesize',side_effect=n.NeuralSpeechError('Natural voice not ready')):
            self.assertEqual(self.request('/api/speech',{'text':'Kumusta','language':'tl'})[0],422)
        info=self.request('/api/speech')[1]
        self.assertEqual(set(info['neuralVoices']),set(n.VOICES)|{'zh-TW'})
        self.assertEqual(info['version'],'2.5.17')
        self.assertEqual(self.request('/.lf-voice-models/as/verified.json')[0],404)
    def test_bengali_romanization(self):
        self.assertTrue(server.romanize_server.romanize('বাংলা','bn').startswith('bā'))
        self.assertEqual(server.romanize_server.romanize('Hello','en'),'')
    def test_bad_request_and_private_paths(self):
        self.assertEqual(self.online(q='')[0],400)
        self.assertEqual(self.request('/api/online',{'text':'hello','source':'en','target':'es'},origin='https://bad.example')[0],403)
        self.assertEqual(self.request('/server.py')[0],404)
        self.assertEqual(self.request('/.lf-server-models/bootstrap-verified.json')[0],404)
        self.assertEqual(self.request('/server-models.json',method='HEAD')[0],404)
    def test_external_rate_limit(self):
        url='https://api.mymemory.translated.net/get?q=hello&langpair=en%7Ces'
        mock=MagicMock();mock.open.return_value.__enter__.return_value.read.return_value=b'{"responseStatus":429,"responseDetails":"quota"}'
        path='/api/translate?url='+urllib.parse.quote(url,safe='')
        with patch.object(server,'build_opener',return_value=mock):
            self.assertEqual(self.request(path)[0],429)
            self.assertEqual(self.request(path)[0],503)
            self.assertEqual(mock.open.call_count,1)

class ModelTests(unittest.TestCase):
    def test_routes(self):
        self.assertEqual(m.route('en','es'),[('en','es')]);self.assertEqual(m.route('es','en'),[('es','en')])
        self.assertEqual(m.route('fr','de'),[('fr','en'),('en','de')])
        self.assertEqual(m.route('en','zh-TW'),[('en','zh')])
        self.assertEqual(m.route('tl','en'),[('tl','en')])
        self.assertEqual(m.route('en','mr'),[('en','mr')])
        self.assertEqual(m.route('mr','en'),[('mr','en')])
        self.assertEqual(m.route('hi','mr'),[('hi','en'),('en','mr')])
        self.assertEqual(m.route('as','en'),[('as','en')])
        self.assertEqual(m.route('en','as'),[('en','as')])
        self.assertEqual(m.route('zh-TW','zh-CN'),[])
    def make_zip(self,p,unsafe=False):
        with zipfile.ZipFile(p,'w') as z:
            z.writestr('pair/metadata.json',json.dumps({'from_code':'en','to_code':'es'}))
            z.writestr('pair/sentencepiece.model','test tokenizer')
            z.writestr('pair/model/model.bin','test model')
            z.writestr('pair/model/config.json','{}')
            z.writestr('pair/stanza/metadata.json','{}')
            if unsafe:z.writestr('../escaped.py','unexpected')
    def test_new_direct_and_pivot_routes(self):
        for lang in ("ta","gu","km"):
            for a,b in (("en",lang),(lang,"en")):
                self.assertEqual(m.route(a,b),[(a,b)])
            self.assertEqual(m.route("fr",lang),[("fr","en"),("en",lang)])
        self.assertEqual(m.MANIFEST["en>km"]["source_prefix"],">>khm<<")
        self.assertEqual(m.installed_path("as","en"),m.installed_path("gu","en"))
        self.assertEqual(m.MANIFEST["en>mr"]["kind"],"paar")
        self.assertTrue(m.MANIFEST["en>km"]["experimental"])
    def test_markup_rejected_and_retried(self):
        bad="प्रत्येक शब्द पूर्ण करा@ action"
        good="सतत बोलण्याची चाचणी घेणे"
        self.assertFalse(m.output_quality("testing speech all the time",bad,"mr"))
        self.assertTrue(m.output_quality("testing speech all the time",good,"mr"))
        self.assertFalse(m.output_quality("testing speech all the time","untranslated text","mr"))
        tr=MagicMock();tr.translate_batch.side_effect=[[MagicMock(hypotheses=[["bad"]])],[MagicMock(hypotheses=[["good"]])]]
        sp=MagicMock();sp.encode.return_value=["testing","speech"];sp.decode.side_effect=[bad,good]
        with patch.object(m,"_load",return_value=(tr,sp,sp,"")):
            self.assertEqual(m._translate_direction("testing speech all the time","en","mr"),good)
        self.assertEqual(tr.translate_batch.call_count,2)
        tr.translate_batch.side_effect=None
        tr.translate_batch.return_value=[MagicMock(hypotheses=[["bad"]])]
        sp.decode.side_effect=None;sp.decode.return_value=bad
        with patch.object(m,"_load",return_value=(tr,sp,sp,"")):
            with self.assertRaises(m.ModelError):m._translate_direction("testing speech all the time","en","mr")
    def test_safe_extract(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);archive=p/'model.zip'
            self.make_zip(archive)
            m.extract_model(archive,p/'ok','en','es')
            self.assertTrue((p/'ok/model/model.bin').is_file())
            self.assertFalse((p/'ok/stanza').exists())
            self.make_zip(archive,True)
            with self.assertRaises(m.ModelError):m.extract_model(archive,p/'bad','en','es')
            self.assertFalse((p/'escaped.py').exists())
    def test_translation_batch(self):
        tr=MagicMock();tr.translate_batch.return_value=[MagicMock(hypotheses=[['hola','mundo']])]
        sp=MagicMock();sp.encode.return_value=['hello','world'];sp.decode.return_value='hola mundo'
        with patch.object(m,'_load',return_value=(tr,sp,sp,'')),patch.object(m,'ensure_route',return_value=[('en','es')]):
            self.assertEqual(m.translate('hello world','en','es'),'hola mundo')
            self.assertEqual(tr.translate_batch.call_args.args[0],[['hello','world']])
    def test_mr_separate_tokenizers_and_batching(self):
        tr=MagicMock()
        tr.translate_batch.return_value=[MagicMock(hypotheses=[['नमस्कार']]),MagicMock(hypotheses=[['मित्र']])]
        src=MagicMock();src.encode.side_effect=[['hello'],['friend']]
        target=MagicMock();target.decode.side_effect=['नमस्कार','मित्र']
        with patch.object(m,'_load',return_value=(tr,src,target,'')):
            self.assertEqual(m._translate_direction('Hello.\nFriend.','en','mr'),'नमस्कार\nमित्र')
        self.assertEqual(tr.translate_batch.call_count,1)
        self.assertEqual(tr.translate_batch.call_args.args[0],[['hello','</s>'],['friend','</s>']])
        self.assertEqual(tr.translate_batch.call_args.kwargs['beam_size'],2)
        self.assertEqual(src.decode.call_count,0)
        self.assertEqual(target.decode.call_count,2)
    def test_opus_extract(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);a=p/'opus.zip'
            def build(reference,unsafe=False):
                with zipfile.ZipFile(a,'w') as z:
                    z.writestr('pair/decoder.yml','models: ['+reference+']\nvocabs: [vocab.yml, vocab.yml]\n')
                    for n in ('source.spm','target.spm','weights.npz','vocab.yml'):
                        z.writestr('pair/'+n,'data')
                    if unsafe:z.writestr('../escape.txt','bad')
            build('./weights.npz')
            m.extract_opus(a,p/'ok')
            self.assertTrue((p/'ok/source.spm').is_file())
            build('../weights.npz')
            with self.assertRaises(m.ModelError):m.extract_opus(a,p/'invalid')
            build('weights.npz',True)
            with self.assertRaises(m.ModelError):m.extract_opus(a,p/'unsafe')
            self.assertFalse((p/'escape.txt').exists())
    def test_assamese_prefix_and_coverage(self):
        tr=MagicMock();tr.translate_batch.return_value=[MagicMock(hypotheses=[['নমস্কাৰ']])]
        sp=MagicMock();sp.encode.return_value=['hello'];sp.decode.return_value='নমস্কাৰ'
        with patch.object(m,'_load',return_value=(tr,sp,sp,'')):
            self.assertEqual(m._translate_direction('Hello','en','as'),'নমস্কাৰ')
        self.assertEqual(tr.translate_batch.call_args.args[0],[['hello','</s>']])
        self.assertEqual(m.MANIFEST['en>as']['standard']['source_prefix'],'>>asm<<')
        self.assertEqual(len(m.language_coverage()),79)
    def test_repetitive_output_rejected_or_retried(self):
        tr=MagicMock();tr.translate_batch.side_effect=[
            [MagicMock(hypotheses=[['好']*20])],[MagicMock(hypotheses=[['你好']])]]
        sp=MagicMock();sp.encode.return_value=['hello'];sp.decode.return_value='你好'
        with patch.object(m,'_load',return_value=(tr,sp,sp,'')):
            self.assertEqual(m._translate_direction('Hello','en','zh'),'你好')
        self.assertEqual(tr.translate_batch.call_count,2)
        self.assertEqual(tr.translate_batch.call_args.kwargs['no_repeat_ngram_size'],4)
    def test_chinese_conversion(self):
        with patch.object(m,'ensure_route',return_value=[('en','zh')]),patch.object(m,'_translate_direction',return_value='汉语') as translate,patch.object(m,'converter') as cv:
            cv.return_value.convert.return_value='漢語'
            self.assertEqual(m.translate('Chinese','en','zh-TW'),'漢語')
            translate.assert_called_once_with('Chinese','en','zh')
            cv.assert_called_once_with('s2t')
    def test_model_urls(self):
        f=m.MANIFEST['en>es']['file']
        self.assertTrue(m.permitted_url(m.PRIMARY+f,f))
        self.assertFalse(m.permitted_url('https://evil.example/'+f,f))
        self.assertFalse(m.permitted_url(m.PRIMARY+f+'?x=1',f))
        opus=m.MANIFEST['mr>en'];self.assertTrue(m.permitted_url(opus['url'],opus['file']))
        self.assertFalse(m.permitted_url(opus['url'].replace('mr-en','fr-en'),opus['file']))
        self.assertFalse(m.permitted_url(opus['url']+'?x=1',opus['file']))
if __name__=='__main__':unittest.main()
