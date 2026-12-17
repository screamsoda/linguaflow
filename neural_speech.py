"""CPU-only neural voices downloaded and tested on Render, never on user devices."""
import argparse, io, json, os, subprocess, sys, time, unicodedata, wave
from pathlib import Path
from collections import OrderedDict
from threading import Lock

ROOT = Path(__file__).resolve().parent
VOICE_ROOT = Path(os.environ.get("LF_VOICE_ROOT", str(ROOT / ".lf-voice-models")))
MMS_FILES = ("model.onnx", "config.json", "tokenizer_config.json", "vocab.json", "README.md")
PIPER_BG = "bg/bg_BG/dimitar/medium/bg_BG-dimitar-medium.onnx"
PIPER_TL = "tl_PH-filipino-medium-model.onnx"
VOICES = {
    "as": ("MMS neural", "naklitechie/mms-tts-as-ONNX", "603c21a5120d0d967f109ec6abe5e05923ca073f", MMS_FILES, "নমস্কাৰ। আপুনি কেনে আছে?", "CC BY-NC 4.0"),
    "bn": ("MMS neural", "naklitechie/mms-tts-bn-ONNX", "8e6501cf9a255dcdb83a1c1a28d6fb7d95957fd1", MMS_FILES, "নমস্কার। আপনি কেমন আছেন?", "CC BY-NC 4.0"),
    "mr": ("MMS neural", "naklitechie/mms-tts-mr-ONNX", "96e4d4ed1f379ea1205aac504423b1b4ab6ebe95", MMS_FILES, "नमस्कार. तुम्ही कसे आहात?", "CC BY-NC 4.0"),
    "bg": ("Piper neural (Dimitar)", "rhasspy/piper-voices", "6249c8a9178e606f0de19227d5426e5dfaf9fc9e", (PIPER_BG, PIPER_BG+".json", "bg/bg_BG/dimitar/medium/MODEL_CARD"), "Здравейте. Как сте?", "Dataset CC0"),
    "tl": ("Piper neural (Filipino, experimental)", "IhorShevchuk/piper-voice-tl-filipino", "f2cfe5d746916654b656a441bee21d5bb6e0886b", (PIPER_TL, PIPER_TL+".json", "README.md"), "Magandang umaga sa inyong lahat.", "CC BY-NC-SA 4.0"),
}
CACHE = OrderedDict()
CACHE_BYTES = 0
LOCK = Lock()
MAX_CACHE_BYTES = 3 * 1024 * 1024

class NeuralSpeechError(Exception): pass

def model_dir(lang):
    return VOICE_ROOT / (lang + "-" + VOICES[lang][2][:12])

def installed(lang):
    return all((model_dir(lang)/f).is_file() for f in VOICES[lang][3])

def verified(lang):
    try:
        marker = json.loads((model_dir(lang)/"verified.json").read_text())
        return installed(lang) and marker["revision"] == VOICES[lang][2] and marker["waveBytes"] > 1000
    except (OSError, ValueError, KeyError, TypeError):
        return False

def status():
    return {lang: {"engine": v[0], "ready": verified(lang), "license": v[5], "repo": v[1]}
            for lang,v in VOICES.items()}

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

def synth_mms(directory,text):
    import numpy as np
    import onnxruntime as ort
    vocab=json.loads((directory/"vocab.json").read_text(encoding="utf-8"))
    tok=json.loads((directory/"tokenizer_config.json").read_text(encoding="utf-8"))
    cfg=json.loads((directory/"config.json").read_text(encoding="utf-8"))
    ids=np.asarray([mms_tokens(text,vocab,tok)],dtype=np.int64)
    session=ort.InferenceSession(str(directory/"model.onnx"),sess_options=session_options(ort),
                                 providers=["CPUExecutionProvider"])
    inputs={}
    for n in session.get_inputs():
        name=n.name
        dtype={"tensor(int64)":np.int64,"tensor(int32)":np.int32,"tensor(float)":np.float32,
               "tensor(bool)":np.bool_}.get(n.type)
        if dtype is None: raise NeuralSpeechError("Unsupported ONNX input type: "+n.type)
        if name=="input_ids": inputs[name]=ids.astype(dtype)
        elif name=="attention_mask": inputs[name]=np.ones(ids.shape,dtype=dtype)
        else: raise NeuralSpeechError("Unsupported MMS input: "+name)
    output_names=[o.name for o in session.get_outputs()]
    selected="waveform" if "waveform" in output_names else output_names[0]
    return wav_bytes(session.run([selected],inputs)[0],int(cfg.get("sampling_rate",16000)))

def synth_piper(directory,lang,text):
    from piper import PiperVoice
    model=directory/VOICES[lang][3][0]
    voice=PiperVoice.load(str(model),config_path=str(model)+".json",use_cuda=False)
    buf=io.BytesIO()
    with wave.open(buf,"wb") as f:
        voice.synthesize_wav(text,f)
    return buf.getvalue()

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

def synth_worker(lang,text):
    if not installed(lang): raise NeuralSpeechError("Voice model was not installed")
    if hasattr(os,"sched_getaffinity"):
        try: os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
        except OSError: pass
    directory=model_dir(lang)
    return validate_wav(synth_mms(directory,text) if VOICES[lang][0].startswith("MMS") else synth_piper(directory,lang,text))

def invoke(lang,text,build=False):
    env=os.environ.copy()
    env.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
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

def synthesize(lang,text):
    """Serialize with translation inference to limit memory."""
    global CACHE_BYTES
    import server_models
    if lang not in VOICES or not verified(lang):
        raise NeuralSpeechError("Natural voice is not installed and verified for this language. Check Render build logs or select a system voice.")
    k=(lang,text)
    with LOCK:
        cached=CACHE.get(k)
        if cached and time.monotonic()-cached[0]<300:
            CACHE.move_to_end(k)
            return cached[1]
        if cached:
            CACHE_BYTES-=len(CACHE.pop(k)[1])
    if not server_models.INFERENCE.acquire(timeout=15):
        raise NeuralSpeechError("Server is busy translating or speaking. Try again shortly.")
    try:
        server_models.release_active_model()
        data=invoke(lang,text)
    finally:
        server_models.INFERENCE.release()
    if len(data)<=MAX_CACHE_BYTES:
        with LOCK:
            if k in CACHE: CACHE_BYTES-=len(CACHE.pop(k)[1])
            CACHE[k]=(time.monotonic(),data);CACHE_BYTES+=len(data)
            while CACHE_BYTES>MAX_CACHE_BYTES or len(CACHE)>24:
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
            wav=invoke(lang,v[4],build=True)
            marker.write_text(json.dumps({"revision":v[2],"waveBytes":len(wav)}),encoding="utf-8")
            print("PASS neural speech:",lang,v[0],len(wav),"bytes",flush=True)
        except Exception as e:
            print("WARNING neural speech unavailable:",lang,type(e).__name__,str(e)[:180],flush=True)
    print("Neural speech ready:",sum(v["ready"] for v in status().values()),"of",len(VOICES),flush=True)

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--bootstrap",action="store_true")
    ap.add_argument("--worker",choices=VOICES)
    a=ap.parse_args()
    if a.worker:
        try:
            data=synth_worker(a.worker,sys.stdin.buffer.read(16000).decode("utf-8"))
            sys.stdout.buffer.write(data)
        except Exception as e:
            print(type(e).__name__,str(e)[:180],file=sys.stderr)
            sys.exit(1)
    elif a.bootstrap: bootstrap()
    else: print(json.dumps(status(),indent=2))
