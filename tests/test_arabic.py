import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from romanize_server import romanize
class ArabicRomanizationTests(unittest.TestCase):
    def test_phrases(self):
        self.assertEqual(romanize('صباح الخير','ar'),'ṣabāḥ al-khayr')
        self.assertEqual(romanize('مرحبا، كيف حالك؟','ar'),'marḥaban, kayfa ḥāluka / ḥāluki? (approx. pronunciation)')
    def test_marked(self):
        self.assertEqual(romanize('مَرْحَبًا','ar'),'marḥaban (approx. pronunciation)')
        self.assertEqual(romanize('اَلشَّمْسُ','ar'),'ash-shamsu (approx. pronunciation)')
    def test_unwritten(self):
        self.assertIn('short vowels unwritten',romanize('المدفع','ar'))
        self.assertEqual(romanize('Hello','en'),'')
        self.assertEqual(romanize('hola','es'),'')
