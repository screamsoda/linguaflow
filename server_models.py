"""Independent server-side text translation, using official Argos model packages.

Only fixed, reviewed model archive names from server-models.json may be downloaded.
The browser never receives model files. There is no remote inference API or key.
"""
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import argparse, gc, importlib.util, json, os, re, shutil, stat, tempfile, time, zipfile

ROOT = Path(__file__).resolve().parent
MODEL_ROOT = Path(os.getenv("LF_MODEL_DIR", str(ROOT / ".lf-server-models"))).resolve()
MANIFEST = json.loads((ROOT / "server-models.json").read_text(encoding="utf-8"))["models"]
PRIMARY = "https://data.argosopentech.com/argospm/v1/"
SECONDARY = "https://argos-net.com/v1/"
MODEL_NAME = re.compile(r"translate-[a-z]{2,3}_[a-z]{2,3}-[0-9_]+\.argosmodel\Z")
CORE = (("en", "es"), ("es", "en"))
MAX_ARCHIVE = 180 * 1024**2
MAX_UNPACKED = 300 * 1024**2
MAX_DISK = 2 * 1024**3
LOCK = Lock()
INFERENCE = Lock()
DOWNLOADS = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lf-model")
PENDING = {}
FAILED = {}
ACTIVE = None
# Restrict the model loader and inference to the smallest practical CPU footprint.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("CT2_PACKED_GEMM", "0")

class ModelError(Exception):
    def __init__(self, message, code="unavailable"):
        super().__init__(message)
        self.code = code

def deps_ready():
    return all(importlib.util.find_spec(x) is not None for x in ("ctranslate2", "sentencepiece"))

def code(c):
    return {"zh-CN":"zh", "zh-TW":"zt", "no":"nb", "fil":"tl"}.get(c, c)

def key(f,t):
    return f + ">" + t

def route(f,t):
    f,t=code(f),code(t)
    if f==t:
        return []
    if key(f,t) in MANIFEST:
        return [(f,t)]
    if f!="en" and t!="en" and key(f,"en") in MANIFEST and key("en",t) in MANIFEST:
        return [(f,"en"),("en",t)]
    raise ModelError("Server model does not cover this language direction", "unsupported")

def installed_path(f,t):
    return MODEL_ROOT / MANIFEST[key(f,t)]["file"].removesuffix(".argosmodel")

def installed(f,t):
    p=installed_path(f,t)
    return (p/"metadata.json").is_file() and (p/"sentencepiece.model").is_file() and (p/"model"/"model.bin").is_file()

def permitted_url(url, filename):
    u=urlsplit(url)
    return u.scheme=="https" and not u.query and not u.fragment and (
        (u.netloc=="data.argosopentech.com" and u.path=="/argospm/v1/"+filename) or
        (u.netloc=="argos-net.com" and u.path=="/v1/"+filename))

class ModelRedirect(HTTPRedirectHandler):
    def __init__(self,filename):
        super().__init__(); self.filename=filename
    def redirect_request(self,req,fp,status,msg,headers,newurl):
        if not permitted_url(newurl,self.filename):
            raise ModelError("Model host returned an unexpected redirect")
        return super().redirect_request(req,fp,status,msg,headers,newurl)

def disk_bytes():
    return sum(p.stat().st_size for p in MODEL_ROOT.rglob("*") if p.is_file())

def transfer(url, dest, filename):
    if not MODEL_NAME.fullmatch(filename) or not permitted_url(url, filename):
        raise ModelError("Model URL is not allowlisted")
    started=time.monotonic()
    with build_opener(ModelRedirect(filename)).open(Request(url,headers={"User-Agent":"LinguaFlow/2.5.7"}), timeout=30) as resp:
        length=resp.headers.get("Content-Length")
        if length and int(length)>MAX_ARCHIVE:
            raise ModelError("Model exceeds the cloud server's package size limit")
        total=0
        with dest.open("wb") as out:
            while True:
                chunk=resp.read(256*1024)
                if not chunk: break
                total+=len(chunk)
                if total>MAX_ARCHIVE or time.monotonic()-started>180:
                    raise ModelError("Model download exceeded the size or time limit")
                out.write(chunk)
    if not zipfile.is_zipfile(dest):
        raise ModelError("Model host did not return a valid archive")

def extract_model(archive, dest, f,t):
    """Extract only inference data, never executable files or archive paths."""
    dest.mkdir()
    with zipfile.ZipFile(archive) as z:
        entries=z.infolist()
        roots=[x.filename for x in entries if PurePosixPath(x.filename).name=="metadata.json"]
        if not roots:
            raise ModelError("Invalid package metadata layout")
        depth=min(len(PurePosixPath(x).parts) for x in roots)
        roots=[x for x in roots if len(PurePosixPath(x).parts)==depth]
        if len(roots)!=1: raise ModelError("Ambiguous model metadata layout")
        parent=PurePosixPath(roots[0]).parent
        selected=[]; total=0; seen=set()
        for info in entries:
            path=PurePosixPath(info.filename)
            if info.is_dir(): continue
            if path.is_absolute() or ".." in path.parts or "\\" in info.filename or stat.S_ISLNK(info.external_attr>>16):
                raise ModelError("Unsafe model archive member")
            try: rel=path.relative_to(parent)
            except ValueError: continue
            is_model=rel.parts[:1]==("model",) and len(rel.parts)==2 and re.fullmatch(r"[a-zA-Z0-9_.-]+",rel.name)
            if str(rel) not in ("metadata.json","sentencepiece.model","README.md","LICENSE","LICENSE.txt") and not is_model:
                continue
            if str(rel) in seen: raise ModelError("Duplicate package file")
            seen.add(str(rel)); total+=info.file_size
            if total>MAX_UNPACKED: raise ModelError("Model exceeds unpacked size limit")
            selected.append((info,rel))
        if not {"metadata.json","sentencepiece.model","model/model.bin"}.issubset(seen):
            raise ModelError("Package does not have the supported SentencePiece/CTranslate2 layout","unsupported")
        for info,rel in selected:
            p=dest.joinpath(*rel.parts)
            p.parent.mkdir(parents=True,exist_ok=True)
            with z.open(info) as src,p.open("wb") as out:
                shutil.copyfileobj(src,out,256*1024)
    data=json.loads((dest/"metadata.json").read_text(encoding="utf-8"))
    if data.get("from_code")!=f or data.get("to_code")!=t or data.get("type","translate")!="translate":
        raise ModelError("Downloaded package language metadata did not match the requested pair")

def prepare(f,t):
    if installed(f,t): return
    MODEL_ROOT.mkdir(parents=True,exist_ok=True)
    filename=MANIFEST[key(f,t)]["file"]
    if not MODEL_NAME.fullmatch(filename):
        raise ModelError("Unrecognized model filename")
    # Account for temporary archive plus unpacked model. No unbounded disk growth.
    if disk_bytes()+MAX_ARCHIVE+MAX_UNPACKED>MAX_DISK:
        raise ModelError("Server model cache is at capacity; administrator must clear unused models")
    with tempfile.TemporaryDirectory(prefix="download-",dir=MODEL_ROOT) as tmp:
        tmp=Path(tmp); archive=tmp/"model.argosmodel"; target=tmp/"contents"
        last=None
        for base in (PRIMARY,SECONDARY):
            try:
                print("Preparing server model",f,"→",t,flush=True)
                transfer(base+filename,archive,filename)
                extract_model(archive,target,f,t)
                # Only a completed, validated directory becomes visible.
                dest=installed_path(f,t)
                if dest.exists(): shutil.rmtree(dest)
                target.rename(dest)
                print("Server model installed:",filename,flush=True)
                return
            except Exception as exc:
                last=exc
                archive.unlink(missing_ok=True)
                if target.exists(): shutil.rmtree(target)
        raise ModelError("Could not prepare server model "+f+" → "+t+": "+str(last))

def _download(f,t):
    try:
        prepare(f,t)
    except Exception as exc:
        with LOCK: FAILED[key(f,t)]=(time.monotonic()+180,str(exc))
    finally:
        with LOCK: PENDING.pop(key(f,t),None)

def ensure_route(f,t):
    if not deps_ready():
        raise ModelError("Server translation dependencies are missing. Update Render's Build Command using the 2.5.7 README.")
    pairs=route(f,t)
    missing=[(a,b) for a,b in pairs if not installed(a,b)]
    if not missing: return pairs
    with LOCK:
        for a,b in missing:
            k=key(a,b); bad=FAILED.get(k)
            if bad and bad[0]>time.monotonic(): raise ModelError(bad[1])
            if k not in PENDING:
                if len(PENDING)>=4: raise ModelError("Server is preparing other language models. Retrying shortly.","busy")
                # Set flag before submitting (worker will remove it under the same lock).
                PENDING[k]=True
                DOWNLOADS.submit(_download,a,b)
    raise ModelError("Preparing language model on the server (nothing is downloaded to your browser).","preparing")

def _load(f,t):
    global ACTIVE
    k=key(f,t)
    if ACTIVE and ACTIVE[0]==k: return ACTIVE[1:]
    # Free old model before loading a new one for the small Render instance.
    if ACTIVE:
        try: ACTIVE[1].unload_model()
        except Exception: pass
        ACTIVE=None
        gc.collect()
    import ctranslate2
    import sentencepiece
    path=installed_path(f,t)
    meta=json.loads((path/"metadata.json").read_text(encoding="utf-8"))
    sp=sentencepiece.SentencePieceProcessor(model_file=str(path/"sentencepiece.model"))
    tr=ctranslate2.Translator(str(path/"model"),device="cpu",compute_type="int8",
                              inter_threads=1,intra_threads=1)
    prefix=meta.get("target_prefix") or ""
    ACTIVE=(k,tr,sp,prefix)
    return tr,sp,prefix

def _segments(line):
    # Preserve sentence boundaries and split long unpunctuated input.
    for sentence in re.split(r"(?<=[.!?;；])\s+|(?<=[。！？।])\s*",line):
        rest=sentence.strip()
        while len(rest)>300:
            cut=max(rest.rfind(" ",0,300),rest.rfind("。",0,300))
            if cut<120: cut=300
            yield rest[:cut].strip(); rest=rest[cut:].strip()
        if rest: yield rest

def _translate_direction(text,f,t):
    tr,sp,prefix=_load(f,t)
    lines=[]
    for line in text.split("\n"):
        result=[]
        for chunk in _segments(line):
            tokens=sp.encode(chunk,out_type=str)
            if not tokens: continue
            # Further split token-heavy writing systems without silently truncating.
            for i in range(0,len(tokens),200):
                part=tokens[i:i+200]
                opts={"beam_size":2,"max_decoding_length":384,"replace_unknowns":True}
                if prefix: opts["target_prefix"]=[[prefix]]
                hyp=tr.translate_batch([part],**opts)[0].hypotheses[0]
                if prefix and hyp and hyp[0]==prefix: hyp=hyp[1:]
                out=sp.decode(hyp).strip()
                if not out: raise ModelError("Server model produced an empty translation")
                result.append(out)
        lines.append(" ".join(result))
    return "\n".join(lines).strip()

def translate(text,f,t):
    pairs=ensure_route(f,t)
    if not pairs: return text
    if not INFERENCE.acquire(timeout=20):
        raise ModelError("Server translation is busy. Retrying shortly.","busy")
    try:
        for a,b in pairs: text=_translate_direction(text,a,b)
        return text
    finally:
        INFERENCE.release()

def status():
    with LOCK:
        pending=list(PENDING)
    installed_list=[k for k in MANIFEST if installed(*k.split(">"))]
    return {
        "engine":"LinguaFlow server (Argos/CTranslate2)",
        "dependenciesAvailable":deps_ready(),
        "coreInstalled":all(installed(*pair) for pair in CORE),
        "buildVerified":(MODEL_ROOT/"bootstrap-verified.json").is_file(),
        "directDirections":len(MANIFEST),
        "installedDirections":installed_list,
        "supportedDirections":sorted(MANIFEST),
        "preparing":pending
    }

def bootstrap():
    if not deps_ready(): raise RuntimeError("Install requirements.txt first")
    MODEL_ROOT.mkdir(parents=True,exist_ok=True)
    marker=MODEL_ROOT/"bootstrap-verified.json"
    marker.unlink(missing_ok=True)
    for a,b in CORE: prepare(a,b)
    tests=[
        ("The dog is sleeping.","en","es",r"(?i)\bperro\b"),
        ("El perro está durmiendo.","es","en",r"(?i)\bdog\b")
    ]
    results=[]
    for phrase,f,t,pattern in tests:
        result=translate(phrase,f,t)
        if result.strip().lower()==phrase.strip().lower() or not re.search(pattern,result):
            raise RuntimeError("Real translation smoke test failed for "+f+" → "+t+": "+result)
        print("PASS independent online engine:",f,"→",t,":",result,flush=True)
        results.append({"source":f,"target":t,"result":result})
    marker.write_text(json.dumps(results,ensure_ascii=False),encoding="utf-8")
    print("Server translation build checks passed",flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--bootstrap",action="store_true")
    args=parser.parse_args()
    if args.bootstrap: bootstrap()
    else: print(json.dumps(status(),indent=2))
