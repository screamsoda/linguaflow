import sys,unittest
from pathlib import Path
from unittest.mock import patch,MagicMock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server_models as m
class Perf(unittest.TestCase):
    def test_cleanup(self):
        self.assertEqual(m.normalize_output("Je▁suis ici.\n▁acteur"),"Je suis ici.\nacteur")
        self.assertFalse(m.output_quality("자, 하기 야, 저 여태","Ì\u0088\u0098ì\u0083\u0089","en"))
        self.assertFalse(m.output_quality("감사합니다.","감사합니다.","en"))
        self.assertTrue(m.output_quality("진정한 셀럽","A real celebrity.","en"))
    def test_timing(self):
        with patch.object(m,"ensure_route",return_value=[("en","fr")]),patch.object(m,"_translate_direction",return_value="Bonjour"):
            self.assertEqual(m.translate("Hello","en","fr"),"Bonjour")
            self.assertEqual(set(m.last_timing()),{"queueMs","loadMs","inferMs"})
    def test_pool_clear(self):
        a=("one",MagicMock(),None,None,"");b=("two",MagicMock(),None,None,"")
        with patch.object(m,"MODEL_POOL",m.OrderedDict([("one",a),("two",b)])),patch.object(m,"ACTIVE",b):
            m.release_active_model()
            a[1].unload_model.assert_called_once();b[1].unload_model.assert_called_once()
            self.assertFalse(m.MODEL_POOL)
