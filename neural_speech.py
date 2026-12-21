"""CPU-only neural voices downloaded and tested on Render, never on user devices."""
import argparse, io, json, os, subprocess, sys, time, unicodedata, wave, queue, threading, atexit
from pathlib import Path
from collections import OrderedDict
from threading import Lock

ROOT = Path(__file__).resolve().parent
VOICE_ROOT = Path(os.environ.get("LF_VOICE_ROOT", str(ROOT / ".lf-voice-models")))
MMS_FILES = ("model.onnx", "config.json", "tokenizer_config.json", "vocab.json", "README.md")
PIPER_BG = "bg/bg_BG/dimitar/medium/bg_BG-dimitar-medium.onnx"
PIPER_TL = "tl_PH-filipino-medium-model.onnx"
PIPER_AR = "ar/ar_JO/kareem/medium/ar_JO-kareem-medium.onnx"
PIPER_VI = "vi/vi_VN/vais1000/medium/vi_VN-vais1000-medium.onnx"
PIPER_TA = "ta/ta_IN/google/medium/ta_IN-google-medium.onnx"
PIPER_GU = "gu/gu_IN/google/medium/gu_IN-google-medium.onnx"
# Snapshot enumerates these Piper voice files in voices.json.
PIPER_REV = "5b44ec7bab7c5822cfec48fbd5aa99db71a823d6"
def piper_entry(label,folder,filename,sample,license):
    model=folder+"/"+filename+".onnx"
    return ("Piper neural ("+label+")","rhasspy/piper-voices",PIPER_REV,
            (model,model+".json",folder+"/MODEL_CARD"),sample,license)
VOICES = {
    "de": piper_entry("Thorsten, German","de/de_DE/thorsten/medium","de_DE-thorsten-medium","Guten Tag. Wie geht es Ihnen?","Dataset CC0"),
    "es": piper_entry("Davefx, Spanish","es/es_ES/davefx/medium","es_ES-davefx-medium","Hola. ¿Cómo estás hoy?","Dataset CC0"),
    "hi": piper_entry("Pratham, Hindi","hi/hi_IN/pratham/medium","hi_IN-pratham-medium","नमस्ते। आप कैसे हैं?","Dataset CC BY-NC-SA 4.0"),
    "zh-CN": piper_entry("Xiao Ya, Mandarin","zh/zh_CN/xiao_ya/medium","zh_CN-xiao_ya-medium","你好！今天过得怎么样？","Non-commercial dataset; see model card"),

    "as": ("MMS neural", "naklitechie/mms-tts-as-ONNX", "603c21a5120d0d967f109ec6abe5e05923ca073f", MMS_FILES, "নমস্কাৰ। আপুনি কেনে আছে?", "CC BY-NC 4.0"),
    "bn": ("MMS neural", "naklitechie/mms-tts-bn-ONNX", "8e6501cf9a255dcdb83a1c1a28d6fb7d95957fd1", MMS_FILES, "নমস্কার। আপনি কেমন আছেন?", "CC BY-NC 4.0"),
    "mr": ("MMS neural", "naklitechie/mms-tts-mr-ONNX", "96e4d4ed1f379ea1205aac504423b1b4ab6ebe95", MMS_FILES, "नमस्कार. तुम्ही कसे आहात?", "CC BY-NC 4.0"),
    "bg": ("Piper neural (Dimitar)", "rhasspy/piper-voices", "6249c8a9178e606f0de19227d5426e5dfaf9fc9e", (PIPER_BG, PIPER_BG+".json", "bg/bg_BG/dimitar/medium/MODEL_CARD"), "Здравейте. Как сте?", "Dataset CC0"),
    "tl": ("Piper neural (Filipino, experimental)", "IhorShevchuk/piper-voice-tl-filipino", "f2cfe5d746916654b656a441bee21d5bb6e0886b", (PIPER_TL, PIPER_TL+".json", "README.md"), "Magandang umaga sa inyong lahat.", "CC BY-NC-SA 4.0"),
    "ar": ("Piper neural (Kareem, Arabic)", "rhasspy/piper-voices", "3aa81dc90fa03bbac332095ba85e1f705d495d13", (PIPER_AR,PIPER_AR+".json","ar/ar_JO/kareem/medium/MODEL_CARD"), "مرحباً، كيف حالك اليوم؟", "See model card and dataset terms"),
    "vi": ("Piper neural (Vietnamese)", "rhasspy/piper-voices", "e929968c3761f1c281875787685a745863db838d", (PIPER_VI,PIPER_VI+".json","vi/vi_VN/vais1000/medium/MODEL_CARD"), "Xin chào, hôm nay bạn có khỏe không?", "Dataset CC BY 4.0"),
    "ta": ("Piper neural (Tamil)", "rhasspy/piper-voices", "613b6e5ad36ddca4e70e171957291483dc244d9f", (PIPER_TA,PIPER_TA+".json","ta/ta_IN/google/medium/MODEL_CARD"), "வணக்கம், நீங்கள் எப்படி இருக்கிறீர்கள்?", "See model card and dataset terms"),
    "gu": ("Piper neural (Gujarati)", "rhasspy/piper-voices", "613b6e5ad36ddca4e70e171957291483dc244d9f", (PIPER_GU,PIPER_GU+".json","gu/gu_IN/google/medium/MODEL_CARD"), "નમસ્તે, તમે કેમ છો?", "See model card and dataset terms"),
    "km": ("MMS neural (Khmer, experimental)", "VanNet2003/mms-tts-khm-onnx", "0786bea2c6068d337964af8a1001cee8df4f84a5", ("onnx/model.onnx",)+MMS_FILES[1:], "សួស្តី តើអ្នកសុខសប្បាយទេ?", "CC BY-NC 4.0"),
}
CACHE = OrderedDict()
CACHE_BYTES = 0
LOCK = Lock()
MAX_CACHE_BYTES = 4 * 1024 * 1024
WORKER_LOCK=threading.RLock()
WORKER=None
IDLE_TIMER=None
IDLE_GENERATION=0
TIMING=threading.local()
WARM_ENABLED=os.getenv("LF_KEEP_VOICE_WARM","1")!="0"
VOICE_IDLE_SECONDS=max(30,min(300,int(os.getenv("LF_VOICE_IDLE_SECONDS","180"))))

class NeuralSpeechError(Exception): pass

def model_dir(lang):
    return VOICE_ROOT / (lang + "-" + VOICES[lang][2][:12])

def installed(lang):
    return all((model_dir(lang)/f).is_file() for f in VOICES[lang][3])

def verified(lang):
    try:
        marker = json.loads((model_dir(lang)/"verified.json").read_text())
        return installed(lang) and marker["revision"] == VOICES[lang][2] and marker["waveBytes"] > 1000 and marker.get("speechBuild")==2512
    except (OSError, ValueError, KeyError, TypeError):
        return False

def voice_language(lang):
    return "zh-CN" if lang=="zh-TW" else lang

def supports(lang):
    return voice_language(lang) in VOICES

def engine_name(lang):
    return VOICES[voice_language(lang)][0]

def status():
    result={lang: {"engine": v[0], "ready": verified(lang), "license": v[5], "repo": v[1]}
            for lang,v in VOICES.items()}
    result["zh-TW"]=dict(result["zh-CN"],engine=result["zh-CN"]["engine"]+" · Traditional text converted to simplified for speech")
    return result

def download(lang):
    from huggingface_hub import hf_hub_download
    _,repo,revision,files,_,_ = VOICES[lang]
    directory=model_dir(lang)
    directory.mkdir(parents=True,exist_ok=True)
    for f in files:
        # Fetch only ONNX file, configs, and attribution, not training checkpoints.
        p=directory/f
        if not p.is_file():
            hf_hub_download(repo_id=repo, filename=f, revision=revision,
                            local_dir=directory, token=False)
        if not p.is_file() or not 0 < p.stat().st_size <= 180*1024*1024:
            p.unlink(missing_ok=True)
            raise NeuralSpeechError("Invalid neural voice file: "+f)

def mms_tokens(text, vocab, config):
    # These models use the original script, not uroman or a phonemizer.
    if config.get("is_uroman") or config.get("phonemize"):
        raise NeuralSpeechError("Unsupported MMS tokenizer")
    text=unicodedata.normalize("NFC",text)
    text=" ".join(text.split())
    if config.get("normalize", True): text=text.lower()
    pad=vocab.get(config.get("pad_token","<pad>"),0)
    tokens=[vocab[c] for c in text if c in vocab]
    if not tokens or not any(i!=pad for i in tokens):
        raise NeuralSpeechError("No supported text for this neural voice")
    if config.get("add_blank",True):
        ids=[pad]
        for i in tokens: ids.extend((i,pad))
        return ids
    return tokens

def wav_bytes(samples, sample_rate):
    import numpy as np
    arr=np.asarray(samples,dtype=np.float32).reshape(-1)
    if not 0.12*sample_rate <= arr.size <= 120*sample_rate or not np.isfinite(arr).all():
        raise NeuralSpeechError("Neural voice produced invalid audio")
    peak=float(np.max(np.abs(arr)))
    if peak < 0.001: raise NeuralSpeechError("Neural voice produced silence")
    pcm=np.clip(arr*(0.9/peak),-1,1)
    buf=io.BytesIO()
    with wave.open(buf,"wb") as f:
        f.setnchannels(1);f.setsampwidth(2);f.setframerate(sample_rate)
        f.writeframes((pcm*32767).astype("<i2").tobytes())
    return buf.getvalue()

def session_options(ort):
    options=ort.SessionOptions()
    options.intra_op_num_threads=1
    options.inter_op_num_threads=1
    options.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
    options.enable_cpu_mem_arena=False
    options.enable_mem_pattern=False
    options.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    return options

def load_mms(directory,lang):
    import numpy as np
    import onnxruntime as ort
    vocab=json.loads((directory/"vocab.json").read_text(encoding="utf-8"))
    tok=json.loads((directory/"tokenizer_config.json").read_text(encoding="utf-8"))
    cfg=json.loads((directory/"config.json").read_text(encoding="utf-8"))
    session=ort.InferenceSession(str(directory/VOICES[lang][3][0]),sess_options=session_options(ort),
                                 providers=["CPUExecutionProvider"])
    input_specs=session.get_inputs()
    output_names=[o.name for o in session.get_outputs()]
    selected="waveform" if "waveform" in output_names else output_names[0]
    sample_rate=int(cfg.get("sampling_rate",16000))
    def run(text):
        ids=np.asarray([mms_tokens(text,vocab,tok)],dtype=np.int64)
        inputs={}
        for n in input_specs:
            name=n.name
            dtype={"tensor(int64)":np.int64,"tensor(int32)":np.int32,"tensor(float)":np.float32,
                   "tensor(bool)":np.bool_}.get(n.type)
            if dtype is None: raise NeuralSpeechError("Unsupported ONNX input type: "+n.type)
            if name=="input_ids": inputs[name]=ids.astype(dtype)
            elif name=="attention_mask": inputs[name]=np.ones(ids.shape,dtype=dtype)
            else: raise NeuralSpeechError("Unsupported MMS input: "+name)
        return wav_bytes(session.run([selected],inputs)[0],sample_rate)
    return run

def load_piper(directory,lang):
    from piper import PiperVoice, SynthesisConfig
    model=directory/VOICES[lang][3][0]
    voice=PiperVoice.load(str(model),config_path=str(model)+".json",use_cuda=False)
    def run(text):
        buf=io.BytesIO()
        with wave.open(buf,"wb") as f:
            if lang in ("ta","gu"):
                voice.synthesize_wav(text,f,syn_config=SynthesisConfig(speaker_id=0))
            else:voice.synthesize_wav(text,f)
        return buf.getvalue()
    return run

def validate_wav(data):
    if not 1000 < len(data) <= 12*1024*1024:
        raise NeuralSpeechError("Neural voice returned invalid audio length")
    import array
    with wave.open(io.BytesIO(data),"rb") as f:
        if f.getsampwidth()!=2 or f.getnchannels()!=1 or f.getframerate()<8000:
            raise NeuralSpeechError("Neural voice returned unsupported WAV format")
        pcm=array.array("h",f.readframes(f.getnframes()))
        if sys.byteorder!="little":pcm.byteswap()
        if len(pcm)<f.getframerate()*0.12 or max(abs(i) for i in pcm)<40:
            raise NeuralSpeechError("Neural voice returned silence")
    return data

def load_worker(lang):
    if not installed(lang): raise NeuralSpeechError("Voice model was not installed")
    if hasattr(os,"sched_getaffinity"):
        try: os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
        except OSError: pass
    directory=model_dir(lang)
    return load_mms(directory,lang) if VOICES[lang][0].startswith("MMS") else load_piper(directory,lang)

def synth_worker(lang,text):
    return validate_wav(load_worker(lang)(text))

def child_env():
    env=os.environ.copy()
    env.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    return env

def invoke(lang,text,build=False):
    env=child_env()
    try:
        p=subprocess.run([sys.executable,str(ROOT/"neural_speech.py"),"--worker",lang],
                         input=text.encode("utf-8"),stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                         timeout=62,env=env)
    except subprocess.TimeoutExpired: raise NeuralSpeechError("Neural speech timed out; try a shorter sentence")
    if p.returncode:
        print("Neural voice worker failed:",lang,"exit",p.returncode,flush=True)
        if build: print(p.stderr.decode("utf-8","replace")[-500:],flush=True)
        raise NeuralSpeechError("Neural voice could not generate audio; check Render speech build and memory")
    return validate_wav(p.stdout)

def available_mib():
    """Container memory headroom, excluding reclaimable inactive page cache.
    Unknown limits deliberately return None, not an optimistic host total."""
    try:
        limit=Path("/sys/fs/cgroup/memory.max").read_text().strip()
        if limit=="max":return None
        usage=int(Path("/sys/fs/cgroup/memory.current").read_text())
        stat=dict(line.split() for line in Path("/sys/fs/cgroup/memory.stat").read_text().splitlines())
        return max(0,(int(limit)-usage+int(stat.get("inactive_file",0)))//(1024**2))
    except (OSError,ValueError):
        try:
            base=Path("/sys/fs/cgroup/memory")
            limit=int((base/"memory.limit_in_bytes").read_text())
            if limit>64*1024**3:return None
            usage=int((base/"memory.usage_in_bytes").read_text())
            stat=dict(line.split() for line in (base/"memory.stat").read_text().splitlines())
            return max(0,(limit-usage+int(stat.get("total_inactive_file",0)))//(1024**2))
        except (OSError,ValueError):return None

def small(entry):
    return entry.get("kind")!="opus" and entry.get("estimatedMiB",500)<=100

def last_timing():
    return getattr(TIMING,"value",{})

class VoiceProcess:
    """Length-framed audio from a single long-lived isolated child."""
    def __init__(self,lang,command=None,log=False):
        self.lang=lang
        self.process=subprocess.Popen(command or [sys.executable,str(ROOT/"neural_speech.py"),"--serve",lang],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=None if log else subprocess.DEVNULL,
            env=child_env(),bufsize=0)
        self.replies=queue.Queue(maxsize=2)
        self.reader=threading.Thread(target=self._read,daemon=True)
        self.reader.start()
    def _read(self):
        try:
            while True:
                header=self.process.stdout.readline(4096)
                if not header: raise EOFError()
                meta=json.loads(header)
                length=int(meta.get("length",0))
                if not 0<=length<=12*1024*1024:raise ValueError("Invalid audio message")
                data=bytearray()
                while len(data)<length:
                    chunk=self.process.stdout.read(length-len(data))
                    if not chunk:raise EOFError()
                    data.extend(chunk)
                self.replies.put((meta,bytes(data)),timeout=2)
        except Exception:
            try:self.replies.put_nowait(({"error":"Voice worker exited"},b""))
            except queue.Full:pass
    def request(self,text):
        try:
            self.process.stdin.write((json.dumps({"text":text},ensure_ascii=False)+"\n").encode("utf-8"))
            self.process.stdin.flush()
            meta,data=self.replies.get(timeout=62)
            if meta.get("error"):raise NeuralSpeechError("Neural voice worker failed; check Render memory or use shorter text.")
            return validate_wav(data),meta
        except queue.Empty:raise NeuralSpeechError("Neural voice timed out; try a shorter sentence")
        except (OSError,EOFError,ValueError):raise NeuralSpeechError("Neural voice worker stopped; retry")
    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=2)
        for stream in (self.process.stdin,self.process.stdout):
            try:stream.close()
            except OSError:pass

def release_worker():
    global WORKER,IDLE_TIMER,IDLE_GENERATION
    with WORKER_LOCK:
        IDLE_GENERATION+=1
        if IDLE_TIMER:IDLE_TIMER.cancel();IDLE_TIMER=None
        if WORKER:
            try:WORKER.close()
            finally:WORKER=None

def before_translation(entry,already_loaded=False):
    # Only retain a warm voice alongside a known-small translation model
    # when the container reports sufficient memory. OPUS conversion and
    # large/unknown models always evict the sole voice worker.
    with WORKER_LOCK:
        if not WORKER:return
        head=available_mib()
        minimum=105 if already_loaded else (150 if entry.get("kind")=="paar" else 230)
        if not small(entry) or head is None or head<minimum:
            release_worker()

def warm_status():
    with WORKER_LOCK:
        return {"enabled":WARM_ENABLED,"activeVoice":WORKER.lang if WORKER and WORKER.process.poll() is None else None,"availableMiB":available_mib(),"idleSeconds":VOICE_IDLE_SECONDS}

def _idle_release(expected,generation):
    with WORKER_LOCK:
        if WORKER is expected and generation==IDLE_GENERATION:release_worker()

def invoke_warm(lang,text):
    global WORKER,IDLE_TIMER,IDLE_GENERATION
    with WORKER_LOCK:
        IDLE_GENERATION+=1
        if IDLE_TIMER:IDLE_TIMER.cancel();IDLE_TIMER=None
        if WORKER and (WORKER.lang!=lang or WORKER.process.poll() is not None):release_worker()
        if not WORKER:WORKER=VoiceProcess(lang)
        try:
            data,meta=WORKER.request(text)
            return data,meta
        except Exception:
            release_worker()
            raise
        finally:
            if WORKER:
                # The voice process exits after idling even if no translation
                # arrives. Retain only one voice, never multiple languages.
                IDLE_TIMER=threading.Timer(VOICE_IDLE_SECONDS,_idle_release,args=(WORKER,IDLE_GENERATION))
                IDLE_TIMER.daemon=True;IDLE_TIMER.start()

atexit.register(release_worker)

def serve_worker(lang):
    """Audio protocol: one JSON header line then exactly length raw bytes."""
    protocol=sys.stdout.buffer
    sys.stdout=sys.stderr
    started=time.perf_counter()
    run=load_worker(lang)
    load_ms=round((time.perf_counter()-started)*1000)
    first=True
    while True:
        line=sys.stdin.buffer.readline(16000)
        if not line:return
        try:
            text=json.loads(line)["text"]
            if not isinstance(text,str) or not text.strip() or len(text)>500:raise ValueError("Invalid input")
            t=time.perf_counter()
            wav=validate_wav(run(text))
            meta={"length":len(wav),"loadMs":load_ms if first else 0,
                  "inferMs":round((time.perf_counter()-t)*1000),"warm":not first}
            first=False
        except Exception as exc:
            print("Synthesis error:",type(exc).__name__,str(exc)[:180],file=sys.stderr)
            meta={"length":0,"error":"Neural synthesis failed"};wav=b""
        protocol.write((json.dumps(meta)+"\n").encode("ascii"))
        protocol.write(wav)
        protocol.flush()

def synthesize(lang,text):
    """Serialize voice and translation inference; keep one reusable voice."""
    global CACHE_BYTES
    import server_models
    if lang=="zh-TW":
        from opencc import OpenCC
        text=OpenCC("t2s").convert(text)
        lang=voice_language(lang)
    TIMING.value={}
    start=time.perf_counter()
    if lang not in VOICES or not verified(lang):
        raise NeuralSpeechError("Natural voice is not installed and verified for this language. Check Render build logs or select a system voice.")
    k=(lang,text)
    with LOCK:
        cached=CACHE.get(k)
        if cached and time.monotonic()-cached[0]<300:
            CACHE.move_to_end(k)
            TIMING.value={"cache":True,"loadMs":0,"inferMs":0,"totalMs":0,"warm":True}
            return cached[1]
        if cached:CACHE_BYTES-=len(CACHE.pop(k)[1])
    if not server_models.INFERENCE.acquire(timeout=15):
        raise NeuralSpeechError("Server is busy translating or speaking. Try again shortly.")
    try:
        head=available_mib()
        with WORKER_LOCK:
            same=bool(WORKER and WORKER.lang==lang and WORKER.process.poll() is None)
        active=server_models.ACTIVE
        entry=server_models.MANIFEST.get(active[0],{}) if active else {}
        threshold=115 if same else (315 if VOICES[lang][0].startswith("MMS") else 245)
        if not active or not small(entry) or head is None or head<threshold:
            server_models.release_active_model()
        if WARM_ENABLED:
            data,meta=invoke_warm(lang,text)
        else:
            release_worker()
            t=time.perf_counter()
            data=invoke(lang,text)
            meta={"loadMs":None,"inferMs":round((time.perf_counter()-t)*1000),"warm":False}
        TIMING.value={**meta,"cache":False,"totalMs":round((time.perf_counter()-start)*1000)}
        print("Neural speech:",lang,"warm" if meta.get("warm") else "cold","load",meta.get("loadMs"),"ms; infer",meta.get("inferMs"),"ms; total",TIMING.value["totalMs"],"ms",flush=True)
        # In extreme memory pressure, sacrifice the warm session rather than
        # leaving a large child in RAM. The just-produced audio is retained.
        head=available_mib()
        if head is not None and head<75:release_worker()
    finally:
        server_models.INFERENCE.release()
    if len(data)<=MAX_CACHE_BYTES:
        with LOCK:
            if k in CACHE:CACHE_BYTES-=len(CACHE.pop(k)[1])
            CACHE[k]=(time.monotonic(),data);CACHE_BYTES+=len(data)
            while CACHE_BYTES>MAX_CACHE_BYTES or len(CACHE)>32:
                CACHE_BYTES-=len(CACHE.popitem(last=False)[1][1])
    return data

def bootstrap():
    # Failed optional voices must not prevent working translations from deploying.
    for lang,v in VOICES.items():
        marker=model_dir(lang)/"verified.json"
        try:
            if verified(lang):
                print("PASS previously verified neural speech:",lang,v[0],flush=True);continue
            marker.unlink(missing_ok=True)
            download(lang)
            # Test the actual persistent process and measure cold vs warm.
            worker=VoiceProcess(lang,log=True)
            try:
                wav,cold=worker.request(v[4])
                wav2,warm=worker.request(v[4].split()[0]+" "+v[4].split()[-1])
            finally:worker.close()
            marker.write_text(json.dumps({"revision":v[2],"waveBytes":len(wav),"speechBuild":2512,
                "coldMs":cold.get("loadMs",0)+cold.get("inferMs",0),"warmMs":warm.get("inferMs",0)}),encoding="utf-8")
            print("PASS neural speech:",lang,v[0],len(wav),"bytes; cold",cold,"warm",warm,flush=True)
        except Exception as e:
            print("WARNING neural speech unavailable:",lang,type(e).__name__,str(e)[:180],flush=True)
    print("Neural speech ready:",sum(v["ready"] for v in status().values()),"of",len(VOICES),flush=True)

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--bootstrap",action="store_true")
    ap.add_argument("--worker",choices=VOICES)
    ap.add_argument("--serve",choices=VOICES)
    a=ap.parse_args()
    if a.worker:
        try:
            data=synth_worker(a.worker,sys.stdin.buffer.read(16000).decode("utf-8"))
            sys.stdout.buffer.write(data)
        except Exception as e:
            print(type(e).__name__,str(e)[:180],file=sys.stderr)
            sys.exit(1)
    elif a.serve:
        try:serve_worker(a.serve)
        except Exception as e:
            print(type(e).__name__,str(e)[:180],file=sys.stderr);sys.exit(1)
    elif a.bootstrap: bootstrap()
    else: print(json.dumps(status(),indent=2))
