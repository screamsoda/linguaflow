"""Study romanization: common MSA words + explicitly written vowels.
Not a diacritizer. Unknown short vowels are not invented."""
import json,re,unicodedata
from pathlib import Path
DATA=json.loads(Path(__file__).with_name('arabic_data.json').read_text(encoding='utf-8'))
WORDS,LETTERS,MARKS=(DATA[k] for k in ('words','letters','marks'))
def clean(s):return re.sub(r'[\u064b-\u065f\u0670]','',s)
def punctuation(s):return s.translate(str.maketrans('؟،؛٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹','?,;01234567890123456789'))
def romanize_arabic(text):
    source=re.sub('[\u0640\u200c\u200d]','',unicodedata.normalize('NFKC',text))
    whole=re.sub(r'[.!?؟،؛]+$','',source.strip())
    if clean(whole) in WORDS and whole==clean(whole):
        return WORDS[whole]+punctuation(source.strip()[len(whole):])
    incomplete=False
    def word(m):
        nonlocal incomplete
        w=m.group()
        if clean(w) in WORDS and w==clean(w):return WORDS[w]
        if not re.search('[\u064b-\u0652\u0670]',w):incomplete=True
        # Unicode orders vowel marks before shadda; handle the cluster as a unit.
        clusters=re.findall(r'[\u0621-\u063a\u0641-\u064a\u0671][\u064b-\u065f\u0670]*|.',w)
        out=[];skip=False
        if len(clusters)>2 and clusters[0][0] in 'اٱ' and clusters[1][0]=='ل':
            nxt=clusters[2][0];sun=nxt in 'تثدذرزسشصضطظلن'
            out.append('a'+LETTERS[nxt]+'-' if sun else 'al-')
            clusters=clusters[2:]
            if sun:clusters[0]=clusters[0].replace('ّ','')
        for i,part in enumerate(clusters):
            if skip:skip=False;continue
            c=part[0];marks=part[1:];v=LETTERS.get(c,c)
            nxt=clusters[i+1] if i+1<len(clusters) else ''
            if c=='ة' and re.search('[ًٌٍَُِ]',marks):v='t'
            if i==0 and c in 'اٱ' and re.search('[َُِ]',marks):v=''
            if 'ّ' in marks:v+=v
            vowel=''.join(MARKS.get(mark,'') for mark in marks)
            if nxt and len(nxt)==1:
                pair=(vowel,nxt)
                if pair in {('a','ا'),('u','و'),('i','ي'),('an','ا')}:
                    vowel={('a','ا'):'ā',('u','و'):'ū',('i','ي'):'ī',('an','ا'):'an'}[pair];skip=True
            out.append(v+vowel)
        return ''.join(out)
    result=punctuation(re.sub(r'[\u0621-\u063a\u0641-\u065f\u0670\u0671]+',word,source))
    return result+(' (spelling; some short vowels unwritten)' if incomplete else ' (approx. pronunciation)')
