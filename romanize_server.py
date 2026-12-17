"""Quick context-aware pinyin and approximate script transliteration, no hosted API."""
import threading, unicodedata, re
from functools import lru_cache
LOCK=threading.RLock()
LATIN_ONLY=lambda s: not any(ch.isalpha() and 'LATIN' not in unicodedata.name(ch,'') for ch in s)
# Bengali/Assamese orthographic fallback, including inherent vowel and vowel signs.
VOWELS=dict(zip('অআইঈউঊঋএঐওঔ',('ô','ā','i','ī','u','ū','ṛ','e','oi','o','ou')))
SIGNS=dict(zip('ািীুূৃেৈোৌ্',('ā','i','ī','u','ū','ṛ','e','oi','o','ou','')))
CONS=dict(zip('কখগঘঙচছজঝঞটঠডঢণতথদধনপফবভমযরলশষসহড়ঢ়য়ৰৱ',('k','kh','g','gh','ṅ','ch','chh','j','jh','ñ','ṭ','ṭh','ḍ','ḍh','ṇ','t','th','d','dh','n','p','ph','b','bh','m','y','r','l','sh','ṣ','s','h','ṛ','ṛh','y','r','w')))
def indic(text,lang):
    out=[]; chars=list(unicodedata.normalize('NFC',text));i=0
    while i<len(chars):
        c=chars[i]
        if c in CONS:
            stem=CONS[c]
            if lang=='as' and c in 'শষস': stem='x'
            if i+1<len(chars) and chars[i+1] in SIGNS:
                i+=1;out.append(stem+SIGNS[chars[i]])
            else:out.append(stem+'ô')
        elif c in VOWELS:out.append(VOWELS[c])
        elif c in 'ংঁঃৎ':out.append({'ং':'ng','ঁ':'̃','ঃ':'ḥ','ৎ':'t'}[c])
        elif c=='।':out.append('.')
        elif c in '\u200c\u200d':pass
        elif '০'<=c<='৯':out.append(str(ord(c)-ord('০')))
        else:out.append(c)
        i+=1
    return ''.join(out)

def romanize(text,lang):
    if lang=='en' or not text or LATIN_ONLY(text):return ''
    if lang=='ar':
        from arabic_roman import romanize_arabic
        return romanize_arabic(text)
    with LOCK:
        if lang in ('zh-CN','zh-TW','zh','zt'):
            from pypinyin import lazy_pinyin, Style
            out=' '.join(lazy_pinyin(text,style=Style.TONE,errors='default')).strip()
            out=re.sub(r'\s+([,.!?，。！？])',r'\1',out)
            return out if LATIN_ONLY(out) and out!=text else ''
        if lang in ('bn','as'):
            out=indic(text,lang)
            if LATIN_ONLY(out) and out!=text:return out+' (approx. spelling)'
        if lang=='ja':
            from pykakasi import kakasi
            out=' '.join(item['hepburn'] for item in kakasi().convert(text))
            if LATIN_ONLY(out) and out!=text:return out+' (approx.)'
        # Other non-Latin scripts get broad, approximate ASCII transliteration.
        from anyascii import anyascii
        out=anyascii(text)
        return out+' (approx. spelling)' if out.strip() and out!=text and any(x.isalpha() for x in out) and LATIN_ONLY(out) else ''
