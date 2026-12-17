from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlsplit, parse_qs
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import HTTPError
from pathlib import Path
import json, os, webbrowser, threading
VERSION='2.5.5'
ALLOWED={('translate.googleapis.com','/translate_a/single'),('translate.google.com','/translate_a/single'),('api.mymemory.translated.net','/get')}
def allowed(url):
    u=urlsplit(url)
    return u.scheme=='https' and (u.netloc,u.path) in ALLOWED
class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl): raise ValueError('Unsupported provider redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)
class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        origin=self.headers.get('Origin',''); origins=os.environ.get('LF_ALLOWED_ORIGINS','').split(',');
        if origin and origin in [x.strip() for x in origins]: self.send_header('Access-Control-Allow-Origin',origin); self.send_header('Vary','Origin')
        self.send_header('Cache-Control','no-store'); super().end_headers()
    def reply(self,status,obj):
        data=json.dumps(obj,ensure_ascii=False).encode('utf-8')
        self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        p=urlsplit(self.path)
        if p.path=='/api/health': return self.reply(200,{'app':'LinguaFlow Web','version':VERSION})
        if p.path not in ('/api/translate','/translate'): return super().do_GET()
        try:
            url=parse_qs(p.query)['url'][0]
            if not allowed(url): return self.reply(400,{'error':'Provider not allowed'})
            with build_opener(SafeRedirect()).open(Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'application/json'}),timeout=20) as r:
                data=r.read(2000001)
            if len(data)>2000000: raise ValueError('Provider response too large')
            try: obj=json.loads(data)
            except (ValueError,UnicodeError): return self.reply(502,{'error':'Provider returned non-JSON content'})
            return self.reply(200,obj)
        except HTTPError as e: return self.reply(e.code,{'error':'Provider HTTP '+str(e.code)})
        except Exception as e: return self.reply(502,{'error':str(e)})
    def log_message(self,fmt,*args): pass
if __name__=='__main__':
    os.chdir(Path(__file__).resolve().parent)
    try: server=ThreadingHTTPServer(('0.0.0.0' if os.environ.get('PORT') else '127.0.0.1',int(os.environ.get('PORT','8766'))),Handler)
    except OSError as e: raise SystemExit('Cannot start LinguaFlow: '+str(e)+'; close the previous server first.')
    url='http://127.0.0.1:8766/'
    print('LinguaFlow Web '+VERSION+' — '+url,flush=True)
    if not os.environ.get('PORT'): threading.Timer(.3,lambda:webbrowser.open(url)).start()
    server.serve_forever()
