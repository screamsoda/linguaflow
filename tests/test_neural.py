"""Pure unit tests; the Render build performs real model synthesis checks."""
import io, struct, sys, tempfile, unittest, wave
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import neural_speech as n
import server_models

class NeuralTests(unittest.TestCase):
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
        with patch.object(n,'verified',return_value=True),patch.object(n,'invoke',return_value=data) as invoke,patch.object(server_models,'release_active_model') as release:
            self.assertEqual(n.synthesize('as','example'),data)
            self.assertEqual(n.synthesize('as','example'),data)
            invoke.assert_called_once_with('as','example')
            release.assert_called_once()
        n.CACHE.clear();n.CACHE_BYTES=0
    def test_verified_only_after_audio(self):
        with tempfile.TemporaryDirectory() as d,patch.object(n,'VOICE_ROOT',Path(d)):
            self.assertFalse(n.verified('as'))
            self.assertFalse(n.status()['as']['ready'])
            with self.assertRaises(n.NeuralSpeechError):n.synthesize('as','Example')
