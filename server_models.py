"""Independent server-side text translation, using official Argos and OPUS-MT model packages.

Only fixed, reviewed model archive names from server-models.json may be downloaded.
The browser never receives model files. There is no remote inference API or key.
"""
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from concurrent.futures import ThreadPoolExecutor
from collections import OrderedDict
from threading import Lock, local
import argparse, gc, importlib.util, json, os, re, shutil, stat, tempfile, time, zipfile, subprocess, sys

ROOT = Path(__file__).resolve().parent
MODEL_ROOT = Path(os.getenv("LF_MODEL_DIR", str(ROOT / ".lf-server-models"))).resolve()
MANIFEST = json.loads((ROOT / "server-models.json").read_text(encoding="utf-8"))["models"]
# Optional standard-quality model selection, retaining the previous Argos/OPUS paths.
if os.getenv("LF_FAST_INDIC")=="0":
    for k,entry in list(MANIFEST.items()):
        if entry.get("kind")=="paar" and "standard" in entry:MANIFEST[k]=entry["standard"]
PRIMARY = "https://data.argosopentech.com/argospm/v1/"
SECONDARY = "https://argos-net.com/v1/"
MODEL_NAME = re.compile(r"translate-[a-z]{2,3}_[a-z]{2,3}-[0-9_]+\.argosmodel\Z")
CORE = (("en", "es"), ("es", "en"), ("en", "hi"), ("hi", "en"), ("en", "mr"), ("mr", "en"), ("en", "as"), ("as", "en"), ("en", "zh"), ("zh", "en"), ("en", "bn"), ("bn", "en"), ("en", "bg"), ("bg", "en"))
NEW_DIRECTIONS = (("en","ta"),("ta","en"),("en","gu"),("gu","en"),("en","km"),("km","en"))
OPUS_MAX_ARCHIVE = 400 * 1024**2
OPUS_MAX_UNPACKED = 650 * 1024**2
OPUS_MAX_CONVERTED = 300 * 1024**2
BEAM_SIZE = 2 if os.getenv("LF_BEAM_SIZE") == "2" else 1
MAX_ARCHIVE = 180 * 1024**2
MAX_UNPACKED = 300 * 1024**2
MAX_DISK = 4 * 1024**3
LOCK = Lock()
INFERENCE = Lock()
DOWNLOADS = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lf-model")
PENDING = {}
FAILED = {}
ACTIVE = None
MODEL_POOL = OrderedDict()
def bounded_env(name,default,low,high):
    try:return max(low,min(high,int(os.getenv(name,str(default)))))
    except ValueError:return default
# Free Render keeps one resident model. Raise only on a higher-memory instance.
MODEL_CACHE_SIZE=bounded_env("LF_MODEL_CACHE_SIZE",1,1,5)
TRANSLATION_THREADS=bounded_env("LF_TRANSLATION_THREADS",1,1,4)
TIMINGS=local()
def last_timing():return dict(getattr(TIMINGS,"value",{}))

# Restrict the model loader and inference to the smallest practical CPU footprint.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("HF_HUB_DISABLE_XET","1")
os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN","1")
# Use CT2 engine default packed GEMM for faster CPU decoding; set CT2_PACKED_GEMM=0 if memory pressure occurs.

class ModelError(Exception):
    def __init__(self, message, code="unavailable"):
        super().__init__(message)
        self.code = code

def deps_ready():
    return all(importlib.util.find_spec(x) is not None for x in ("ctranslate2", "sentencepiece"))

def code(c):
    return {"zh-CN":"zh", "zh-TW":"zh", "zt":"zh", "no":"nb", "fil":"tl"}.get(c, c)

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
    return MODEL_ROOT / MANIFEST[key(f,t)]["file"].removesuffix(".argosmodel").removesuffix(".zip")

def installed(f,t):
    p=installed_path(f,t)
    tokenizers=("source.spm","target.spm") if MANIFEST[key(f,t)].get("kind")=="opus" else ("sentencepiece.model",)
    return (p/"metadata.json").is_file() and all((p/x).is_file() for x in tokenizers) and (p/"model"/"model.bin").is_file()

def permitted_url(url, filename):
    if any(v.get("kind")=="opus" and v["file"]==filename and v["url"]==url for v in MANIFEST.values()):
        return True
    if not MODEL_NAME.fullmatch(filename): return False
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

def transfer(url, dest, filename, max_archive=MAX_ARCHIVE):
    if not permitted_url(url, filename):
        raise ModelError("Model URL is not allowlisted")
    started=time.monotonic()
    with build_opener(ModelRedirect(filename)).open(Request(url,headers={"User-Agent":"LinguaFlow/2.5.12"}), timeout=30) as resp:
        length=resp.headers.get("Content-Length")
        if length and int(length)>max_archive:
            raise ModelError("Model exceeds the cloud server's package size limit")
        total=0
        with dest.open("wb") as out:
            while True:
                chunk=resp.read(256*1024)
                if not chunk: break
                total+=len(chunk)
                if total>max_archive or time.monotonic()-started>300:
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

def extract_opus(archive,dest):
    """Extract fixed model data and validate the decoder's local file references."""
    dest.mkdir()
    with zipfile.ZipFile(archive) as z:
        entries=z.infolist()
        roots=[PurePosixPath(x.filename).parent for x in entries if PurePosixPath(x.filename).name=="decoder.yml"]
        if len(roots)!=1: raise ModelError("OPUS archive must contain one decoder.yml")
        parent=roots[0]; seen=set(); total=0
        for info in entries:
            path=PurePosixPath(info.filename)
            if path.is_absolute() or ".." in path.parts or "\\" in info.filename or stat.S_ISLNK(info.external_attr>>16):
                raise ModelError("Unsafe OPUS archive member")
            if info.is_dir(): continue
            try: rel=path.relative_to(parent)
            except ValueError: continue
            if len(rel.parts)!=1 or not re.fullmatch(r"[a-zA-Z0-9_.-]+",rel.name): continue
            if rel.suffix not in (".npz",".yml",".yaml",".spm",".txt",".json",".md") and rel.name!="LICENSE": continue
            if rel.name in seen: raise ModelError("Duplicate OPUS archive member")
            seen.add(rel.name); total+=info.file_size
            if total>OPUS_MAX_UNPACKED: raise ModelError("OPUS archive exceeds unpacked size limit")
            with z.open(info) as src,(dest/rel.name).open("wb") as out:
                shutil.copyfileobj(src,out,256*1024)
    if not {"decoder.yml","source.spm","target.spm"}.issubset(seen):
        raise ModelError("OPUS package is missing its decoder or tokenizers")
    import yaml
    config=yaml.safe_load((dest/"decoder.yml").read_text(encoding="utf-8"))
    models=config.get("models",[]); vocabs=config.get("vocabs",[])
    if len(models)!=1 or len(vocabs) not in (1,2): raise ModelError("Unexpected OPUS decoder configuration")
    def local_name(name):
        if not isinstance(name,str): raise ModelError("Invalid OPUS model reference")
        p=PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or len(p.parts)!=1 or p.name not in seen:
            raise ModelError("Unsafe or missing OPUS decoder reference")
        return p.name
    config["models"]=[local_name(x) for x in models]
    config["vocabs"]=[local_name(x) for x in vocabs]
    (dest/"decoder.yml").write_text(yaml.safe_dump(config),encoding="utf-8")

def prepare_opus(f,t,entry):
    # Conversion occurs on the server during deployment, in an isolated child
    # process so its large temporary float32 weights are released immediately.
    if disk_bytes()+OPUS_MAX_ARCHIVE+OPUS_MAX_UNPACKED+OPUS_MAX_CONVERTED>MAX_DISK:
        raise ModelError("Not enough free server model cache space for OPUS conversion")
    with tempfile.TemporaryDirectory(prefix="opus-",dir=MODEL_ROOT) as root:
        root=Path(root); archive=root/"model.zip"; original=root/"original"; target=root/"contents"
        print("Preparing official OPUS-MT server model",f,"→",t,flush=True)
        transfer(entry["url"],archive,entry["file"],OPUS_MAX_ARCHIVE)
        extract_opus(archive,original); archive.unlink()
        target.mkdir()
        with INFERENCE:
            import neural_speech
            neural_speech.release_worker()
            release_active_model()
            subprocess.run([sys.executable,"-c",
              "import sys; from ctranslate2.converters import OpusMTConverter; OpusMTConverter(sys.argv[1]).convert(sys.argv[2], quantization='int8')",
              str(original),str(target/"model")],check=True,timeout=600)
        if not (target/"model"/"model.bin").is_file():
            raise ModelError("OPUS conversion did not produce an inference model")
        for name in ("source.spm","target.spm","LICENSE","LICENSE.txt","README.md"):
            if (original/name).is_file(): shutil.copy2(original/name,target/name)
        (target/"metadata.json").write_text(json.dumps({"from_code":f,"to_code":t,"kind":"opus","license":"Apache-2.0","source":entry["url"]}),encoding="utf-8")
        if sum(x.stat().st_size for x in target.rglob("*") if x.is_file())>OPUS_MAX_CONVERTED:
            raise ModelError("Converted OPUS model is too large")
        dest=installed_path(f,t)
        if dest.exists(): shutil.rmtree(dest)
        target.rename(dest)
        print("Server model installed:",entry["file"],flush=True)

def prepare_paar(f,t,entry):
    """Fetch just pinned public int8 weights and tokenizers; no remote model code."""
    if disk_bytes()+100*1024**2>MAX_DISK:raise ModelError("Model cache is at capacity")
    from huggingface_hub import snapshot_download
    if not re.fullmatch(r"udgamlabs/Paar-en-(as|hi|bn|mr|ta|gu)",entry["repo"]) or not re.fullmatch(r"[a-f0-9]{40}",entry["revision"]):
        raise ModelError("Unapproved compact model")
    with tempfile.TemporaryDirectory(prefix="paar-",dir=MODEL_ROOT) as tmp:
        tmp=Path(tmp);download=tmp/"download";target=tmp/"contents"
        print("Preparing compact Paar model",f,"→",t,flush=True)
        snapshot_download(repo_id=entry["repo"], revision=entry["revision"], token=False,
            allow_patterns=["ct2-int8/*.bin","ct2-int8/*.json","ct2-int8/*.spm","ct2-int8/*.txt","LICENSE","NOTICE"],
            local_dir=str(download),max_workers=2)
        model=download/"ct2-int8"
        if not (model/"source.spm").is_file() or not (model/"model.bin").is_file() or not (model/"config.json").is_file():
            raise ModelError("Compact model incomplete")
        if sum(x.stat().st_size for x in model.rglob("*") if x.is_file())>80*1024**2:raise ModelError("Compact model exceeded size budget")
        target.mkdir()
        shutil.copy2(model/"source.spm",target/"sentencepiece.model")
        model.rename(target/"model")
        for name in ("LICENSE","NOTICE"):
            if (download/name).is_file():shutil.copy2(download/name,target/name)
        (target/"metadata.json").write_text(json.dumps({"from_code":f,"to_code":t,"kind":"paar","source":entry["repo"],"revision":entry["revision"],"license":"Apache-2.0"}),encoding="utf-8")
        dest=installed_path(f,t)
        if dest.exists():shutil.rmtree(dest)
        target.rename(dest)
        print("Server model installed:",entry["file"],flush=True)

def prepare(f,t):
    if installed(f,t): return
    MODEL_ROOT.mkdir(parents=True,exist_ok=True)
    entry=MANIFEST[key(f,t)]
    if entry.get("kind")=="paar":
        prepare_paar(f,t,entry)
        return
    if entry.get("kind")=="opus":
        prepare_opus(f,t,entry)
        return
    filename=entry["file"]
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
        raise ModelError("Server translation dependencies are missing. Update Render's Build Command using the 2.5.12 README.")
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

def _trim_memory():
    gc.collect()
    try:
        import ctypes
        trim=getattr(ctypes.CDLL(None), "malloc_trim", None)
        if trim: trim(0)
    except Exception: pass

def release_active_model():
    """Release every cached translation model before memory-intensive voice work."""
    global ACTIVE
    models=list(MODEL_POOL.values())
    if ACTIVE and not any(x is ACTIVE for x in models):models.append(ACTIVE)
    for item in models:
        try:item[1].unload_model()
        except Exception:pass
    MODEL_POOL.clear();ACTIVE=None
    if models:_trim_memory()

def _load(f,t):
    global ACTIVE
    k=key(f,t)
    import neural_speech
    neural_speech.before_translation(MANIFEST[k],k in MODEL_POOL or bool(ACTIVE and ACTIVE[0]==k))
    if k in MODEL_POOL:
        ACTIVE=MODEL_POOL[k];MODEL_POOL.move_to_end(k)
        return ACTIVE[1:]
    if ACTIVE and ACTIVE[0]==k:return ACTIVE[1:]
    started=time.perf_counter()
    if MODEL_CACHE_SIZE==1:
        release_active_model()
    else:
        # A conservative memory check prevents multi-model caching on a 512 MiB service.
        head=neural_speech.available_mib()
        reserve=max(300,int(MANIFEST[k].get("estimatedMiB",115))*3)
        while MODEL_POOL and (len(MODEL_POOL)>=MODEL_CACHE_SIZE or head is None or head<reserve):
            _,old=MODEL_POOL.popitem(last=False)
            if ACTIVE is old:ACTIVE=None
            try:old[1].unload_model()
            except Exception:pass
            del old
            _trim_memory();head=neural_speech.available_mib()
    import ctranslate2
    import sentencepiece
    path=installed_path(f,t)
    meta=json.loads((path/"metadata.json").read_text(encoding="utf-8"))
    opus=MANIFEST[k].get("kind")=="opus"
    sp=sentencepiece.SentencePieceProcessor(model_file=str(path/("source.spm" if opus else "sentencepiece.model")))
    target_sp=sentencepiece.SentencePieceProcessor(model_file=str(path/"target.spm")) if opus else sp
    tr=ctranslate2.Translator(str(path/"model"),device="cpu",compute_type="int8",
                              inter_threads=1,intra_threads=TRANSLATION_THREADS)
    prefix=meta.get("target_prefix") or ""
    ACTIVE=(k,tr,sp,target_sp,prefix)
    MODEL_POOL[k]=ACTIVE
    if hasattr(TIMINGS,"value"):TIMINGS.value["loadMs"]+=round((time.perf_counter()-started)*1000)
    print("Server model loaded:",k,round(time.perf_counter()-started,2),"s",flush=True)
    return tr,sp,target_sp,prefix

def _segments(line):
    # Preserve sentence boundaries and split long unpunctuated input.
    for sentence in re.split(r"(?<=[.!?;；])\s+|(?<=[。！？।])\s*",line):
        rest=sentence.strip()
        while len(rest)>300:
            cut=max(rest.rfind(" ",0,300),rest.rfind("。",0,300))
            if cut<120: cut=300
            yield rest[:cut].strip(); rest=rest[cut:].strip()
        if rest: yield rest

# Obvious UI/translation-corpus artifacts, not a semantic accuracy test.
ARTIFACT = re.compile(r"@\s*(?:action|info|label|title|option|item|tooltip|button|menu|status|warning|error|context)\b|</?(?:g|x|ph|mrk|seg|span|div)\b[^>]*>|\[UNK\]|<unk>",re.I)
TARGET_SCRIPT = {"mr":r"[\u0900-\u097f]","hi":r"[\u0900-\u097f]","ta":r"[\u0b80-\u0bff]","gu":r"[\u0a80-\u0aff]","as":r"[\u0980-\u09ff]","bn":r"[\u0980-\u09ff]","km":r"[\u1780-\u17ff]","bg":r"[\u0400-\u04ff]","zh":r"[\u3400-\u9fff]","ar":r"[\u0600-\u06ff]"}
def normalize_output(out):
    # SentencePiece underscore is a token boundary, not visible text.
    return "\n".join(re.sub(r"[ \t]+"," ",x.replace("\u2581"," ")).strip() for x in out.split("\n"))
def output_quality(source,out,target):
    if not out or not out.strip():return False
    if re.search(r"[\u0080-\u009f\ufffd]|(?:Ã|Â|ì|ë)[\u0080-\u00bf]",out):return False
    if target=="en" and re.search(r"[\uac00-\ud7af]",source):
        hangul=len(re.findall(r"[\uac00-\ud7af]",out))
        if hangul>max(1,len(out)//8):return False
    if ARTIFACT.search(out) and not ARTIFACT.search(source):return False
    # Don't reject isolated names, URLs, digits, or abbreviations. A phrase
    # of normal prose must contain the expected script for these targets.
    prose_source=len(re.findall(r"[A-Za-z]{2,}",source))>=2 or len(source.split())>=3
    if target in TARGET_SCRIPT and prose_source and not re.search(TARGET_SCRIPT[target],out):
        return False
    return True

def _translate_direction(text,f,t):
    tr,sp,target_sp,prefix=_load(f,t)
    lines=[[] for _ in text.split("\n")]
    batch=[]; indices=[]; originals=[]
    entry=MANIFEST[key(f,t)]
    source_prefix=entry.get("source_prefix","")
    compact=entry.get("kind")=="paar"
    token_limit=127 if compact else 200
    def suspicious(hyp,part,limit):
        # Full decode limit is likely truncation; repeated 4-token blocks are a
        # strong sign of model failure, not valid translation.
        if not hyp or len(hyp)>=limit:return True
        if len(hyp)>max(24,len(part)*5+16):return True
        for span in range(1,min(12,len(hyp)//4)+1):
            for i in range(0,len(hyp)-span*4+1):
                unit=hyp[i:i+span]
                if unit*4==hyp[i:i+span*4]:return True
        return False
    def flush():
        if not batch:return
        limit=min(384,max(32,4*max(map(len,batch))+16))
        opts={"beam_size":2 if t=="mr" or (f,t)==("ko","en") else BEAM_SIZE,"max_decoding_length":limit,"replace_unknowns":True,"max_batch_size":4}
        if prefix:opts["target_prefix"]=[[prefix] for _ in batch]
        results=tr.translate_batch(list(batch),**opts)
        def decoded(hyp):
            if prefix and hyp and hyp[0]==prefix:hyp=hyp[1:]
            if compact:hyp=[p for p in hyp if p!="</s>"]
            return normalize_output(target_sp.decode(hyp))
        for i,part,source,result in zip(indices,batch,originals,results):
            hyp=result.hypotheses[0]
            bad=suspicious(hyp,part,limit)
            out="" if bad else decoded(hyp)
            if bad or not output_quality(source,out,t):
                retry_limit=min(384,max(64,len(part)*5+24))
                retry={"beam_size":3,"max_decoding_length":retry_limit,"repetition_penalty":1.15,"no_repeat_ngram_size":4,"replace_unknowns":True}
                if prefix:retry["target_prefix"]=[[prefix]]
                hyp=tr.translate_batch([part],**retry)[0].hypotheses[0]
                if suspicious(hyp,part,retry_limit):raise ModelError("Server model produced a repetitive or incomplete translation","quality")
                out=decoded(hyp)
                if not output_quality(source,out,t):raise ModelError("Server model produced an invalid translation (markup or wrong script). Try a clearer sentence or another engine.","quality")
            lines[i].append(out)
        batch.clear();indices.clear();originals.clear()
    for i,line in enumerate(text.split("\n")):
        for chunk in _segments(line):
            tokens=sp.encode(chunk,out_type=str)
            # A compact model was trained with a 128-token input context.
            # Split rather than truncating; append its required end-of-source token.
            for j in range(0,len(tokens),token_limit):
                part=([source_prefix] if source_prefix else [])+tokens[j:j+token_limit]
                if compact:part.append("</s>")
                batch.append(part);indices.append(i);originals.append(chunk)
                if len(batch)>=4:flush()
    flush()
    return "\n".join(" ".join(parts) for parts in lines).strip()

from functools import lru_cache
@lru_cache(maxsize=2)
def converter(direction):
    from opencc import OpenCC
    return OpenCC(direction)

def translate(text,f,t):
    TIMINGS.value={"queueMs":0,"loadMs":0,"inferMs":0}
    traditional_source=f in ("zh-TW","zt")
    traditional_target=t in ("zh-TW","zt")
    if f==t:return text
    pairs=ensure_route(f,t)
    if not pairs and not (traditional_source or traditional_target):return text
    queued_at=time.perf_counter()
    if not INFERENCE.acquire(timeout=20):
        raise ModelError("Server translation is busy. Retrying shortly.","busy")
    TIMINGS.value["queueMs"]=round((time.perf_counter()-queued_at)*1000)
    work_at=time.perf_counter()
    try:
        if traditional_source:text=converter("t2s").convert(text)
        for a,b in pairs: text=_translate_direction(text,a,b)
        if traditional_target:text=converter("s2t").convert(text)
        return text
    finally:
        TIMINGS.value["inferMs"]=max(0,round((time.perf_counter()-work_at)*1000)-TIMINGS.value["loadMs"])
        INFERENCE.release()

def language_coverage():
    languages=json.loads((ROOT/"app-languages.json").read_text(encoding="utf-8"))
    result={}
    for lang in languages:
        def direction(f,t):
            try:
                pairs=route(f,t)
                return "ready" if all(installed(*p) for p in pairs) else "prepare on server"
            except ModelError:return "external fallback only"
        result[lang]={"fromEnglish":direction("en",lang),"toEnglish":direction(lang,"en")}
    return result

def additional_build_results():
    try:return json.loads((MODEL_ROOT/"extra-verified-2512.json").read_text(encoding="utf-8"))
    except (OSError,ValueError):return {}

def status():
    with LOCK:
        pending=list(PENDING)
    installed_list=[k for k in MANIFEST if installed(*k.split(">"))]
    return {
        "engine":"LinguaFlow server (Argos/OPUS-MT/Paar/CTranslate2)",
        "compactIndicDirections":[k for k,e in MANIFEST.items() if e.get("kind")=="paar"],
        "activeDirection":ACTIVE[0] if ACTIVE else None,
        "residentDirections":list(MODEL_POOL),"modelCacheSize":MODEL_CACHE_SIZE,"translationThreads":TRANSLATION_THREADS,
        "beamSize":BEAM_SIZE,
        "dependenciesAvailable":deps_ready(),
        "coreInstalled":all(installed(*pair) for pair in CORE),
        "buildVerified":(MODEL_ROOT/"bootstrap-verified.json").is_file(),
        "directDirections":len(MANIFEST),
        "installedDirections":installed_list,
        "supportedDirections":sorted(MANIFEST),
        "languageCoverage":language_coverage(),
        "experimentalDirections":[k for k,v in MANIFEST.items() if v.get("experimental")],
        "additionalBuildResults":additional_build_results(),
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
        ("El perro está durmiendo.","es","en",r"(?i)\bdog\b"),
        ("The dog is sleeping.","en","hi",r"[\u0900-\u097f]"),
        ("मैं घर जा रहा हूँ।","hi","en",r"(?i)\b(home|house)\b"),
        ("The dog is sleeping.","en","mr",r"[\u0900-\u097f]"),
        ("मी घरी जात आहे.","mr","en",r"(?i)\b(home|house)\b"),
        ("The dog is sleeping.","en","as",r"[\u0980-\u09ff]"),
        ("মই ঘৰলৈ গৈ আছোঁ।","as","en",r"[A-Za-z]"),
        ("The dog is sleeping.","en","bn",r"[\u0980-\u09ff]"),
        ("আমি বাড়ি যাচ্ছি।","bn","en",r"[A-Za-z]"),
        ("The dog is sleeping.","en","bg",r"[\u0400-\u04ff]"),
        ("Кучето спи.","bg","en",r"[A-Za-z]"),
        ("The dog is sleeping.","en","zh-CN",r"[\u3400-\u9fff]"),
        ("我正在吃饭。","zh-CN","en",r"[A-Za-z]"),
        ("The dog is sleeping.","en","zh-TW",r"[\u3400-\u9fff]"),
        ("我正在吃飯。","zh-TW","en",r"[A-Za-z]")
    ]
    results=[]
    for phrase,f,t,pattern in tests:
        result=translate(phrase,f,t)
        if result.strip().lower()==phrase.strip().lower() or not re.search(pattern,result):
            raise RuntimeError("Real translation smoke test failed for "+f+" → "+t+": "+result)
        print("PASS independent online engine:",f,"→",t,":",result,flush=True)
        results.append({"source":f,"target":t,"result":result})
    # New languages are prepared and exercised independently so a failed
    # experimental/optional direction cannot block the existing deployment.
    extra_marker=MODEL_ROOT/"extra-verified-2512.json"
    extra_marker.unlink(missing_ok=True)
    extra_samples={
        ("en","ta"):("The dog is sleeping.",r"நாய்"),
        ("ta","en"):("நான் வீட்டிற்குச் செல்கிறேன்.",r"(?i)\b(home|house)\b"),
        ("en","gu"):("The dog is sleeping.",r"કૂતર|કુતર|શ્વાન"),
        ("gu","en"):("હું ઘરે જઈ રહ્યો છું.",r"(?i)\b(home|house)\b"),
        ("en","km"):("Thank you very much.",r"អរគុណ"),
        ("km","en"):("សូមអរគុណច្រើន។",r"(?i)thank"),
    }
    extra={}
    for a,b in NEW_DIRECTIONS:
        k=key(a,b)
        try:
            prepare(a,b)
            phrase,pattern=extra_samples[(a,b)]
            result=translate(phrase,a,b)
            if result.casefold()==phrase.casefold() or not re.search(pattern,result):
                raise RuntimeError("New direction smoke test lacked expected meaning keyword or copied source")
            extra[k]={"verified":True,"experimental":bool(MANIFEST[k].get("experimental"))}
            print("PASS new translation route:",k,":",result,flush=True)
        except Exception as exc:
            extra[k]={"verified":False,"experimental":bool(MANIFEST[k].get("experimental"))}
            print("WARNING new route not verified:",k,type(exc).__name__,str(exc)[:160],flush=True)
    # Pre-stage common additional five-language targets at build time, so
    # first use does not require a series of live model downloads.
    for a,b in (("en","fr"),("en","de"),("en","it"),("en","pt"),("en","ja"),("en","ko")):
        if key(a,b) not in MANIFEST:continue
        try:
            prepare(a,b)
            print("Prepared common target:",key(a,b),flush=True)
        except Exception as exc:print("WARNING optional common model:",key(a,b),type(exc).__name__,flush=True)
    # Exercise the actual reported phrase using the model, not a canned answer.
    try:
        phrase="testing speech all the time"
        result=translate(phrase,"en","mr")
        if not output_quality(phrase,result,"mr"):raise RuntimeError("Invalid translation")
        print("Marathi regression phrase (review meaning):",result,flush=True)
    except Exception as exc:print("WARNING Marathi regression phrase:",type(exc).__name__,str(exc)[:160],flush=True)
    extra_marker.write_text(json.dumps(extra),encoding="utf-8")
    # Prepare the reported Korean -> English live-caption route at deploy time.
    # Optional so an unavailable upstream artifact cannot break all languages.
    try:
        prepare("ko","en")
        value=translate("감사합니다.","ko","en")
        ok=bool(re.search(r"(?i)thank",value))
        print("PASS Korean live translation:" if ok else "WARNING Korean translation quality:",value,flush=True)
    except Exception as exc:
        print("WARNING Korean live route:",type(exc).__name__,str(exc)[:160],flush=True)
    # Release the last model before auxiliary library smoke checks.
    release_active_model()
    # Check full disclosed voice coverage plus actual WAV synthesis.
    subprocess.run([sys.executable,str(ROOT/"speech_synth.py")],check=True,timeout=90)
    subprocess.run([sys.executable,"-c","from romanize_server import romanize; from opencc import OpenCC; assert romanize('你好','zh-CN'); assert romanize('বাংলা','bn'); assert romanize('অসমীয়া','as'); assert OpenCC('s2t').convert('汉语') == '漢語'; print('PASS romanization and Chinese script conversion')"],check=True,timeout=90,cwd=ROOT)
    marker.write_text(json.dumps(results,ensure_ascii=False),encoding="utf-8")
    print("Server translation build checks passed",flush=True)
    subprocess.run([sys.executable,str(ROOT/"neural_speech.py"),"--bootstrap"],check=True,cwd=ROOT)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--bootstrap",action="store_true")
    args=parser.parse_args()
    if args.bootstrap: bootstrap()
    else: print(json.dumps(status(),indent=2))
