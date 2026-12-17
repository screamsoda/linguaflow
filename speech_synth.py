"""Small, API-key-free server speech fallback. eSpeak NG is synthetic, not neural."""
import ctypes as C
import io, os, wave, json, re, threading
from pathlib import Path

LOCK = threading.Lock()
LIB = None
SAMPLE_RATE = 0
CALLBACK = C.CFUNCTYPE(C.c_int, C.POINTER(C.c_short), C.c_int, C.c_void_p)
ACTIVE_BUFFER = None
MAX_SAMPLES = 22050 * 180
VOICE_ALIASES = {
    'en': ('en-us','en'), 'zh-CN': ('cmn','zh'), 'zh-TW': ('cmn','zh'),
    'no': ('nb','no'), 'tl': ('tl','fil'), 'pt': ('pt','pt-br'),
    'hy': ('hy','hyw'), 'fa': ('fa',), 'as': ('as',), 'bn': ('bn',),
    'bg': ('bg',), 'mr': ('mr',), 'he': ('he',), 'sr': ('sr',),
}
LANGS = json.loads(Path(__file__).with_name('app-languages.json').read_text(encoding='utf-8'))

class SpeechError(Exception): pass

@CALLBACK
def receive(wav, n, events):
    if wav and n > 0 and ACTIVE_BUFFER is not None:
        if len(ACTIVE_BUFFER) + n * 2 > MAX_SAMPLES * 2:
            return 1
        ACTIVE_BUFFER.extend(C.string_at(wav,n * 2))
    return 0

def init():
    global LIB, SAMPLE_RATE
    if LIB is not None: return
    import espeakng_loader
    lib = C.CDLL(str(espeakng_loader.get_library_path()))
    lib.espeak_Initialize.argtypes = [C.c_int,C.c_int,C.c_char_p,C.c_int]
    lib.espeak_Initialize.restype = C.c_int
    lib.espeak_SetSynthCallback.argtypes = [CALLBACK]
    lib.espeak_SetSynthCallback.restype = None
    lib.espeak_SetVoiceByName.argtypes = [C.c_char_p]
    lib.espeak_SetVoiceByName.restype = C.c_int
    lib.espeak_SetParameter.argtypes = [C.c_int,C.c_int,C.c_int]
    lib.espeak_SetParameter.restype = C.c_int
    lib.espeak_Synth.argtypes = [C.c_void_p,C.c_size_t,C.c_uint,C.c_int,C.c_uint,C.c_uint,C.POINTER(C.c_uint),C.c_void_p]
    lib.espeak_Synth.restype = C.c_int
    lib.espeak_Synchronize.argtypes = []
    lib.espeak_Synchronize.restype = C.c_int
    # AUDIO_OUTPUT_SYNCHRONOUS = 2. The API expects the parent data directory.
    data = Path(espeakng_loader.get_data_path())
    rate = lib.espeak_Initialize(2,0,os.fsencode(data.parent if data.name=='espeak-ng-data' else data),0x8000)
    if rate <= 0: raise SpeechError('Server speech engine could not initialize')
    lib.espeak_SetSynthCallback(receive)
    LIB, SAMPLE_RATE = lib, rate

def voice(lang):
    if lang not in LANGS: raise SpeechError('Unknown speech language')
    for name in VOICE_ALIASES.get(lang,(lang,)):
        if LIB.espeak_SetVoiceByName(name.encode('ascii')) == 0: return name
    raise SpeechError('No matching server voice for '+LANGS[lang])

def synthesize(text,lang,rate=1):
    global ACTIVE_BUFFER
    if not isinstance(text,str) or not text.strip() or len(text)>500 or '\x00' in text:
        raise SpeechError('Speech requires 1–500 characters')
    if not isinstance(rate,(int,float)) or not 0.5 <= rate <= 2:
        raise SpeechError('Invalid speech speed')
    if not LOCK.acquire(timeout=3): raise SpeechError('Server voice busy; retry')
    try:
        init()
        voice(lang)
        # espeakRATE = 1; set words/minute. Use UTF-8 text, not SSML.
        LIB.espeak_SetParameter(1,round(165*rate),0)
        ACTIVE_BUFFER = bytearray()
        data = C.create_string_buffer(text.encode('utf-8'))
        result = LIB.espeak_Synth(C.cast(data,C.c_void_p), len(data),0,1,0,1,None,None)
        sync = LIB.espeak_Synchronize()
        pcm = bytes(ACTIVE_BUFFER)
        if result != 0 or sync != 0 or len(pcm)<1000 or not any(pcm):
            raise SpeechError('Speech engine did not produce audible data')
        f=io.BytesIO()
        with wave.open(f,'wb') as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(SAMPLE_RATE);w.writeframes(pcm)
        return f.getvalue()
    finally:
        ACTIVE_BUFFER=None
        LOCK.release()

def available_voices():
    with LOCK:
        try: init()
        except Exception: return {}
        out={}
        for lang in LANGS:
            try: out[lang]=voice(lang)
            except SpeechError: pass
        return out

if __name__=='__main__':
    voices=available_voices()
    print('Server voice support:',len(voices),'of',len(LANGS),'app languages',flush=True)
    for lang,text in {'mr':'नमस्कार. तुम्ही कसे आहात?', 'bn':'নমস্কার। আপনি কেমন আছেন?', 'as':'নমস্কাৰ। আপুনি কেনে আছে?', 'bg':'Здравейте. Как сте?', 'zh-CN':'你好，你好吗？','zh-TW':'你好，你好嗎？'}.items():
        audio=synthesize(text,lang)
        print('PASS server WAV speech:',lang,len(audio),'bytes',flush=True)
