"""Pure unit tests; the Render build performs real model synthesis checks."""
import io, struct, sys, tempfile, unittest, wave
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import neural_speech as n
import server_models

class NeuralTests(unittest.TestCase):
    def test_extended_voice_manifest_and_alias(self):
        for lang in ("de","es","hi","zh-CN"):
            self.assertTrue(n.supports(lang))
            entry=n.VOICES[lang]
            self.assertEqual(len(entry[2]),40)
            self.assertTrue(entry[3][0].endswith(".onnx"))
            self.assertEqual(entry[3][1],entry[3][0]+".json")
            self.assertTrue(entry[3][2].endswith("MODEL_CARD"))
        self.assertTrue(n.supports("zh-TW"))
        self.assertEqual(n.engine_name("zh-TW"),n.engine_name("zh-CN"))
        self.assertEqual(n.status()["zh-TW"]["ready"],n.status()["zh-CN"]["ready"])
    def test_native_script_tokenization(self):
        config={'pad_token':'|','add_blank':True,'normalize':True,'phonemize':False}
        vocab={'|':0,'ন':1,'ম':2,' ':3}
        self.assertEqual(n.mms_tokens('নম  নম!',vocab,config),[0,1,0,2,0,3,0,1,0,2,0])
        with self.assertRaises(n.NeuralSpeechError):n.mms_tokens('ABC',vocab,config)
        with self.assertRaises(n.NeuralSpeechError):n.mms_tokens('নম',vocab,{'is_uroman':True})
    def wave(self,amplitude):
        buf=io.BytesIO()
        with wave.open(buf,'wb') as f:
            f.setnchannels(1);f.setsampwidth(2);f.setframerate(16000)
            f.writeframes(struct.pack('<h',amplitude)*3200)
        return buf.getvalue()
    def test_wav_validation(self):
        self.assertEqual(n.validate_wav(self.wave(400)),self.wave(400))
        with self.assertRaises(n.NeuralSpeechError):n.validate_wav(self.wave(0))
    def test_model_lock_and_cached_output(self):
        data=self.wave(200)
        n.CACHE.clear();n.CACHE_BYTES=0
        with patch.object(n,'verified',return_value=True),patch.object(n,'invoke_warm',return_value=(data,{'warm':False,'loadMs':5,'inferMs':10})) as invoke,patch.object(server_models,'release_active_model') as release:
            self.assertEqual(n.synthesize('as','example'),data)
            self.assertEqual(n.synthesize('as','example'),data)
            invoke.assert_called_once_with('as','example')
            release.assert_called_once()
            self.assertTrue(n.last_timing()['cache'])
        n.CACHE.clear();n.CACHE_BYTES=0
    def test_warm_process_protocol(self):
        import base64
        audio=base64.b64encode(self.wave(600)).decode("ascii")
        # Exercise real child pipes without downloading model weights.
        script="import sys,json,base64\nraw=base64.b64decode("+repr(audio)+")\ncount=0\nfor line in sys.stdin:\n json.loads(line); sys.stdout.buffer.write((json.dumps({'length':len(raw),'warm':bool(count),'loadMs':0,'inferMs':1})+'\\n').encode()+raw); sys.stdout.buffer.flush(); count+=1\n"
        worker=n.VoiceProcess("mr",[sys.executable,"-c",script])
        try:
            a,meta=worker.request("first")
            b,second=worker.request("second")
            self.assertEqual(a,b)
            self.assertFalse(meta['warm']);self.assertTrue(second['warm'])
        finally:worker.close()
    def test_memory_guard(self):
        from unittest.mock import MagicMock
        worker=MagicMock()
        with patch.object(n,"WORKER",worker),patch.object(n,"available_mib",return_value=300),patch.object(n,"release_worker") as release:
            n.before_translation({"kind":"paar","estimatedMiB":21},False)
            release.assert_not_called()
            n.before_translation({"kind":"opus","estimatedMiB":320},False)
            release.assert_called_once()
        with patch.object(n,"WORKER",worker),patch.object(n,"available_mib",return_value=50),patch.object(n,"release_worker") as release:
            n.before_translation({"kind":"paar","estimatedMiB":21},True)
            release.assert_called_once()
    def test_verified_only_after_audio(self):
        with tempfile.TemporaryDirectory() as d,patch.object(n,'VOICE_ROOT',Path(d)):
            self.assertFalse(n.verified('as'))
            self.assertFalse(n.status()['as']['ready'])
            with self.assertRaises(n.NeuralSpeechError):n.synthesize('as','Example')
