"""LinguaFlow same-origin/approved-origin translation proxy (no API keys)."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlsplit, parse_qs
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import HTTPError, URLError
from pathlib import Path
from threading import Lock, BoundedSemaphore
from collections import OrderedDict
from email.utils import parsedate_to_datetime
import json, os, time, webbrowser, threading

VERSION = '2.5.21'
import server_models
import speech_synth, romanize_server, neural_speech
ALLOWED = {('translate.googleapis.com', '/translate_a/single'),
           ('translate.google.com', '/translate_a/single'),
           ('api.mymemory.translated.net', '/get')}
DEFAULT_ORIGIN = 'https://screamsoda.github.io'
LOCK = Lock()
COOLDOWN = {}
SLOTS = BoundedSemaphore(8)
MODEL_SLOTS = BoundedSemaphore(5)
AUX_SLOTS = BoundedSemaphore(3)
MODEL_CACHE = OrderedDict()
# Successful small responses are held in memory only, never stored on disk.
CACHE = OrderedDict()
CACHE_LIMIT = 256
CACHE_TTL = 600

def allowed(url):
    u = urlsplit(url)
    return u.scheme == 'https' and (u.netloc, u.path) in ALLOWED and not u.fragment

def provider(url):
    return urlsplit(url).hostname

def remaining(host):
    with LOCK:
        return max(0, int(COOLDOWN.get(host, 0) - time.monotonic() + .999))

def cool(host, seconds):
    with LOCK:
        COOLDOWN[host] = max(COOLDOWN.get(host, 0), time.monotonic() + seconds)

def retry_delay(value, default=120):
    try:
        try:
            seconds = int(value)
        except (TypeError, ValueError):
            seconds = int(parsedate_to_datetime(value).timestamp() - time.time())
        return max(5, min(86400, seconds))
    except (TypeError, ValueError, OverflowError):
        return default

class BlockedRedirect(Exception):
    pass

class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):
            # Do not follow consent, CAPTCHA, sign-in, arbitrary, or internal URLs.
            raise BlockedRedirect('Provider blocked the cloud server or requested a consent/sign-in page')
        return super().redirect_request(req, fp, code, msg, headers, newurl)

class Handler(SimpleHTTPRequestHandler):
    def origin_allowed(self):
        origin=self.headers.get('Origin','')
        if not origin: return True
        configured={x.strip() for x in os.environ.get('LF_ALLOWED_ORIGINS',DEFAULT_ORIGIN).split(',')}
        own_host=self.headers.get('Host','')
        # Render terminates HTTPS; the same-site origin must match the host.
        return origin in configured or origin in ('https://'+own_host,'http://'+own_host)

    def do_OPTIONS(self):
        if not self.origin_allowed(): return self.reply(403,{'error':'Origin not allowed'})
        self.send_response(204)
        self.send_header('Access-Control-Allow-Methods','GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers','Content-Type')
        self.send_header('Access-Control-Max-Age','600')
        self.send_header('Content-Length','0')
        self.end_headers()

    def end_headers(self):
        origin = self.headers.get('Origin', '')
        origins = {x.strip() for x in os.environ.get('LF_ALLOWED_ORIGINS', DEFAULT_ORIGIN).split(',')}
        if origin and self.origin_allowed():
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Access-Control-Expose-Headers', 'Retry-After, X-LinguaFlow-Voice, X-LinguaFlow-Playback-Rate, X-LinguaFlow-Speech-Ms, X-LinguaFlow-Speech-Load-Ms, X-LinguaFlow-Speech-Infer-Ms, X-LinguaFlow-Speech-State')
            self.send_header('Vary', 'Origin')
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def reply(self, status, obj, retry=None):
        data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        if retry is not None:
            self.send_header('Retry-After', str(retry))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def fail(self, host, status, message, seconds=None):
        if seconds:
            cool(host, seconds)
        return self.reply(status, {'error': message, 'provider': host,
                                   'retryAfter': seconds or 0}, seconds)

    def auxiliary(self,path):
        if not self.origin_allowed():return self.reply(403,{'error':'Origin not allowed'})
        try:
            if self.headers.get_content_type()!='application/json':raise ValueError()
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=32000:raise ValueError()
            body=json.loads(self.rfile.read(n))
            text,lang=body['text'],body['language']
            if not isinstance(text,str) or not text.strip() or len(text)>(500 if path=='/api/speech' else 6000) or '\x00' in text or lang not in speech_synth.LANGS:raise ValueError()
        except (ValueError,TypeError,KeyError,AttributeError):return self.reply(400,{'error':'Invalid text or language'})
        if not AUX_SLOTS.acquire(blocking=False):return self.reply(503,{'error':'Speech or romanization server busy; retry'})
        try:
            if path=='/api/romanize':
                return self.reply(200,{'romanization':romanize_server.romanize(text,lang)})
            started=time.perf_counter()
            rate=body.get('rate',1)
            mode=body.get('voiceMode','auto')
            if mode not in ('auto','natural','basic') or not isinstance(rate,(int,float)) or not 0.5<=rate<=2:
                return self.reply(400,{'error':'Invalid voice mode or speech speed'})
            if mode=='natural' or (mode=='auto' and neural_speech.supports(lang)):
                data=neural_speech.synthesize(lang,text)
                engine=neural_speech.engine_name(lang)
                playback_rate=rate
                timing=neural_speech.last_timing()
            else:
                data=speech_synth.synthesize(text,lang,rate)
                engine='Basic eSpeak (synthetic)'
                playback_rate=1
                timing={}
            self.send_response(200)
            self.send_header('X-LinguaFlow-Speech-Ms',str(round((time.perf_counter()-started)*1000)))
            for field,header in [('loadMs','X-LinguaFlow-Speech-Load-Ms'),('inferMs','X-LinguaFlow-Speech-Infer-Ms')]:
                if isinstance(timing.get(field),(int,float)):
                    self.send_header(header,str(round(timing[field])))
            self.send_header('X-LinguaFlow-Speech-State','cached' if timing.get('cache') else 'warm' if timing.get('warm') else 'cold' if timing else 'basic')
            self.send_header('X-LinguaFlow-Voice',engine)
            self.send_header('X-LinguaFlow-Playback-Rate',str(playback_rate))
            self.send_header('Content-Type','audio/wav')
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            try:self.wfile.write(data)
            except (BrokenPipeError,ConnectionResetError):pass
        except (speech_synth.SpeechError,neural_speech.NeuralSpeechError) as e:return self.reply(422,{'error':str(e)})
        except Exception as e:
            print('Auxiliary engine error:',type(e).__name__,flush=True)
            return self.reply(503,{'error':'Server speech or romanization unavailable; check deployment logs'})
        finally:AUX_SLOTS.release()

    def do_POST(self):
        path=urlsplit(self.path).path
        if path in ('/api/speech','/api/tts','/api/romanize'):return self.auxiliary('/api/speech' if path=='/api/tts' else path)
        if path=='/api/detect':
            if not self.origin_allowed():return self.reply(403,{'error':'Origin not allowed'})
            try:
                if self.headers.get_content_type()!='application/json':raise ValueError()
                size=int(self.headers.get('Content-Length','0'))
                if not 1<=size<=24000:raise ValueError()
                text=json.loads(self.rfile.read(size))['text']
                if not isinstance(text,str) or not 1<=len(text)<=3000:raise ValueError()
            except (ValueError,TypeError,KeyError):return self.reply(400,{'error':'Invalid detection request'})
            try:
                from langdetect import detect_langs,DetectorFactory
                DetectorFactory.seed=0
                best=detect_langs(text)[0]
                language={'zh-cn':'zh-CN','zh-tw':'zh-TW','fil':'tl'}.get(best.lang,best.lang)
                if best.prob<0.70:return self.reply(422,{'error':'Source language uncertain; select it manually'})
                return self.reply(200,{'language':language,'confidence':round(best.prob,3)})
            except Exception:return self.reply(422,{'error':'Language detection unavailable or uncertain; select the source manually'})
        if path!='/api/online':
            return self.reply(404,{'error':'Unknown endpoint'})
        if not self.origin_allowed():
            return self.reply(403,{'error':'Origin not allowed'})
        try:
            if self.headers.get_content_type()!='application/json':
                raise ValueError('Expected application/json')
            n=int(self.headers.get('Content-Length','0'))
            if n<1 or n>64000: raise ValueError('Request too large')
            body=json.loads(self.rfile.read(n))
            text,f,t=body['text'],body['source'],body['target']
            if not all(isinstance(x,str) for x in (text,f,t)) or not text.strip() or len(text)>6000:
                raise ValueError('Text must contain 1–6000 characters')
            if not all(len(x)<=12 and x and all(c.isascii() and (c.isalpha() or c=='-') for c in x) for x in (f,t)):
                raise ValueError('Invalid language code')
            bypass=body.get('diagnostic') is True
        except (ValueError,TypeError,KeyError,AttributeError):
            return self.reply(400,{'error':'Invalid translation request (text, source, target required)'})
        cache_key=(f,t,text)
        if not bypass:
            with LOCK:
                cached=MODEL_CACHE.get(cache_key)
                if cached and time.monotonic()-cached[0]<CACHE_TTL:
                    MODEL_CACHE.move_to_end(cache_key)
                elif cached:
                    del MODEL_CACHE[cache_key];cached=None
            if cached:
                return self.reply(200,dict(cached[1],cached=True,serverMs=0,queueMs=0,loadMs=0,inferMs=0))
        if not MODEL_SLOTS.acquire(blocking=False):
            return self.reply(503,{'error':'Server translation is busy','code':'busy'},2)
        try:
            start=time.perf_counter()
            value=server_models.translate(text,f,t)
            elapsed=round((time.perf_counter()-start)*1000)
            print('Online translation:',f,'→',t,elapsed,'ms',flush=True)
            try:
                entries=[server_models.MANIFEST[server_models.key(a,b)] for a,b in server_models.route(f,t)]
            except server_models.ModelError: entries=[]
            labels={'paar':'Paar','opus':'OPUS-MT'}
            result={'translation':value,'engine':'LinguaFlow server (CTranslate2)','source':f,'target':t,'serverMs':elapsed,**server_models.last_timing(),
                    'modelLabel':' / '.join(labels.get(e.get('kind'),'Argos') for e in entries),
                    'experimental':any(e.get('experimental') for e in entries)}
            try:result['romanization']=romanize_server.romanize(value,t) if t not in ('hi','mr') else ''
            except Exception as e:print('Romanization unavailable:',type(e).__name__,flush=True)
            if not bypass and len(text)<2000:
                with LOCK:
                    MODEL_CACHE[cache_key]=(time.monotonic(),result)
                    MODEL_CACHE.move_to_end(cache_key)
                    while len(MODEL_CACHE)>CACHE_LIMIT:MODEL_CACHE.popitem(last=False)
            return self.reply(200,result)
        except server_models.ModelError as e:
            if e.code=='preparing':return self.reply(202,{'error':str(e),'code':e.code},3)
            if e.code=='busy':return self.reply(503,{'error':str(e),'code':e.code},2)
            if e.code in ('unsupported','quality'):return self.reply(422,{'error':str(e),'code':e.code})
            return self.reply(503,{'error':str(e),'code':e.code})
        except Exception as e:
            # Avoid exposing text, local paths, model filenames or tracebacks to clients.
            print('Server engine error:',type(e).__name__,flush=True)
            return self.reply(502,{'error':'Server model inference failed; check Render logs','code':'inference'})
        finally:
            MODEL_SLOTS.release()

    def do_HEAD(self):
        if urlsplit(self.path).path not in ('/', '/index.html', '/local-translation.js', '/translation-worker.js', '/speech-playback.js', '/sw.js', '/photo-vision-worker.js', '/photo-model/tf.min.js', '/photo-model/coco-ssd.min.js', '/photo-model/model.json', '/photo-model/group1-shard1of5', '/photo-model/group1-shard2of5', '/photo-model/group1-shard3of5', '/photo-model/group1-shard4of5', '/photo-model/group1-shard5of5', '/photo-model/tf-backend-wasm.js', '/photo-model/tfjs-backend-wasm.wasm', '/photo-model/tfjs-backend-wasm-simd.wasm', '/photo-model/tfjs-backend-wasm-threaded-simd.wasm', '/photo-model/extra-classifier.json', '/photo-model/extra-classifier.bin', '/photo-model/extra-labels.json', '/photo-model/pose-model.json', '/photo-model/movenet-lightning.bin', '/actions/throw.gif', '/actions/cook.gif', '/actions/run.gif', '/actions/talk.gif', '/actions/hit.gif', '/actions/climb.gif', '/actions/remember.gif', '/actions/think.gif', '/actions/decide.gif', '/actions/get-angry.gif', '/actions/be-tired.gif', '/actions/walk.gif', '/actions/jump.gif', '/actions/dance.gif', '/actions/listen.gif', '/actions/read.gif', '/actions/write.gif', '/actions/eat.gif', '/actions/drink.gif', '/actions/sleep.gif', '/actions/lift.gif', '/actions/open.gif', '/actions/wait.gif', '/actions/smile.gif'):
            self.send_response(404);self.end_headers();return
        return super().do_HEAD()

    def do_GET(self):
        p = urlsplit(self.path)
        if p.path == '/api/health':
            return self.reply(200, {'app': 'LinguaFlow Web', 'version': VERSION})
        if p.path in ('/api/speech','/api/tts'):
            return self.reply(200,{'version':VERSION,'neuralVoices':neural_speech.status(),'basicVoices':speech_synth.available_voices(),'voiceWorker':neural_speech.warm_status()})
        if p.path == '/api/diagnostics':
            return self.reply(200, {'version': VERSION,
                'serverEngine': server_models.status(),
                'serverVoices': speech_synth.available_voices(),
                'neuralVoices': neural_speech.status(),
                'voiceWorker': neural_speech.warm_status(),
                'providers': {host: {'cooldownSeconds': remaining(host)}
                              for host, _ in sorted(ALLOWED)}})
        if p.path not in ('/api/translate', '/translate'):
            # Serve only the website assets, never private model/cache/source paths.
            if p.path not in ('/', '/index.html', '/local-translation.js', '/translation-worker.js', '/speech-playback.js', '/sw.js', '/photo-vision-worker.js', '/photo-model/tf.min.js', '/photo-model/coco-ssd.min.js', '/photo-model/model.json', '/photo-model/group1-shard1of5', '/photo-model/group1-shard2of5', '/photo-model/group1-shard3of5', '/photo-model/group1-shard4of5', '/photo-model/group1-shard5of5', '/photo-model/tf-backend-wasm.js', '/photo-model/tfjs-backend-wasm.wasm', '/photo-model/tfjs-backend-wasm-simd.wasm', '/photo-model/tfjs-backend-wasm-threaded-simd.wasm', '/photo-model/extra-classifier.json', '/photo-model/extra-classifier.bin', '/photo-model/extra-labels.json', '/photo-model/pose-model.json', '/photo-model/movenet-lightning.bin', '/actions/throw.gif', '/actions/cook.gif', '/actions/run.gif', '/actions/talk.gif', '/actions/hit.gif', '/actions/climb.gif', '/actions/remember.gif', '/actions/think.gif', '/actions/decide.gif', '/actions/get-angry.gif', '/actions/be-tired.gif', '/actions/walk.gif', '/actions/jump.gif', '/actions/dance.gif', '/actions/listen.gif', '/actions/read.gif', '/actions/write.gif', '/actions/eat.gif', '/actions/drink.gif', '/actions/sleep.gif', '/actions/lift.gif', '/actions/open.gif', '/actions/wait.gif', '/actions/smile.gif'):
                return self.reply(404,{'error':'Not found'})
            return super().do_GET()
        if not self.origin_allowed():return self.reply(403,{'error':'Origin not allowed'})
        try:
            url = parse_qs(p.query)['url'][0]
            if len(url) > 90000 or not allowed(url):
                return self.reply(400, {'error':'Provider or request not allowed'})
        except (KeyError, ValueError, IndexError):
            return self.reply(400, {'error':'Invalid translation request'})
        host = provider(url)
        now = time.monotonic()
        with LOCK:
            cached = CACHE.get(url)
            if cached and now - cached[0] < CACHE_TTL:
                CACHE.move_to_end(url)
            elif cached:
                del CACHE[url]
                cached = None
        if cached:
            return self.reply(200, cached[1])
        wait = remaining(host)
        if wait:
            return self.reply(503, {'error': f'Provider cooling down ({wait}s); try the LinguaFlow server engine',
                                    'provider': host, 'retryAfter': wait}, wait)
        if not SLOTS.acquire(blocking=False):
            return self.reply(503, {'error':'Translation server busy; retry shortly', 'retryAfter':2}, 2)
        try:
            with build_opener(SafeRedirect()).open(Request(url, headers={
                'User-Agent':'Mozilla/5.0', 'Accept':'application/json'}), timeout=12) as r:
                data = r.read(2000001)
            if len(data) > 2000000:
                return self.fail(host, 502, 'Provider response too large')
            try:
                obj = json.loads(data)
            except (ValueError, UnicodeError):
                return self.fail(host, 502, 'Provider returned non-JSON content', 90)
            if host == 'api.mymemory.translated.net':
                status = str(obj.get('responseStatus','')) if isinstance(obj,dict) else ''
                details = str(obj.get('responseDetails','')) if isinstance(obj,dict) else ''
                warning = str((obj.get('responseData') or {}).get('translatedText','')) if isinstance(obj,dict) and isinstance(obj.get('responseData'),dict) else ''
                if status in ('429','403') or any(term in details.lower() for term in ('quota','too many requests','usage limit','daily limit')) or warning.upper().startswith('MYMEMORY WARNING:'):
                    return self.fail(host, 429, 'MyMemory quota/rate limit reached', 900)
                if status != '200':
                    return self.reply(502, {'error':'MyMemory: '+(details[:180] or 'Invalid response')})
            if len(data) <= 32768 and len(url) <= 4096:
                with LOCK:
                    CACHE[url] = (time.monotonic(), obj)
                    CACHE.move_to_end(url)
                    while len(CACHE) > CACHE_LIMIT:
                        CACHE.popitem(last=False)
            return self.reply(200,obj)
        except BlockedRedirect as e:
            return self.fail(host,503,str(e),300)
        except HTTPError as e:
            if e.code == 429:
                return self.fail(host,429,'Provider HTTP 429 (rate limit)',retry_delay(e.headers.get('Retry-After'),900))
            if e.code in (403, 404, 408, 500, 502, 503, 504):
                return self.fail(host,e.code,'Provider HTTP '+str(e.code),90)
            return self.fail(host,e.code,'Provider HTTP '+str(e.code))
        except (URLError, TimeoutError, OSError):
            return self.fail(host,502,'Provider network connection failed',90)
        except Exception:
            return self.fail(host,502,'Provider request failed',60)
        finally:
            SLOTS.release()

    def log_message(self, fmt, *args):
        pass

if __name__ == '__main__':
    os.chdir(Path(__file__).resolve().parent)
    try:
        server = ThreadingHTTPServer(('0.0.0.0' if os.environ.get('PORT') else '127.0.0.1',
                                      int(os.environ.get('PORT','8766'))),Handler)
    except OSError as e:
        raise SystemExit('Cannot start LinguaFlow: '+str(e)+'; close the previous server first.')
    url = 'http://127.0.0.1:8766/'
    print('LinguaFlow Web '+VERSION+' — '+url,flush=True)
    if not os.environ.get('PORT'):
        threading.Timer(.3,lambda:webbrowser.open(url)).start()
    server.serve_forever()
