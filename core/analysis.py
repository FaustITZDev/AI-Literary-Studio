from collections import Counter
import re
from .search import WORD,STOP
CLICHES=["a chill ran down","heart skipped a beat","all of a sudden","little did","couldn't help but","слёзы навернулись","сердце пропустило удар",
         "в воздухе повисла тишина","всё изменилось","не мог не"]
def analyze(text,stoplist=()):
    words=WORD.findall(text)
    sentences=[s for s in re.split(r"(?<=[.!?…])\s+|\n+",text.strip()) if WORD.search(s)]
    lengths=[len(WORD.findall(s)) for s in sentences]
    repeated=Counter(w.casefold() for w in words if len(w)>3 and w.casefold() not in STOP)
    paragraphs=[v for v in re.split(r"\n\s*\n",text.strip()) if v]
    dialogue=[l for l in text.splitlines() if re.match(r'^\s*[—–«"“]',l)]
    marks=[]
    for phrase in sorted(set(CLICHES)|set(stoplist),key=lambda s:-len(s)):
        if not phrase:continue
        for m in re.finditer(re.escape(phrase),text,re.I):
            marks.append({"phrase":m.group(),"start":m.start(),"end":m.end(),"kind":"cliche"})
            if len(marks)>=250:break
        if len(marks)>=250:break
    for term,count in repeated.most_common(8):
        if count<3:continue
        for m in re.finditer(r"(?<!\w)"+re.escape(term)+r"(?!\w)",text,re.I):
            marks.append({"phrase":m.group(),"start":m.start(),"end":m.end(),"kind":"repetition"})
            if len(marks)>=400:break
        if len(marks)>=400:break
    if marks:
        ends = {m[k] for m in marks for k in ("start","end")}
        pairs = {}; units = 0
        for i,ch in enumerate(text):
            if i in ends:pairs[i] = units
            units += 2 if ord(ch)>0xFFFF else 1
        if len(text) in ends:pairs[len(text)] = units
        for mark in marks:
            mark["start_utf16"] = pairs[mark["start"]]
            mark["end_utf16"] = pairs[mark["end"]]
    return {"words":len(words),"characters":len(text),"sentences":len(sentences),"paragraphs":len(paragraphs),"avg_sentence_words":round(len(words)/max(1,len(sentences)),1),
      "sentence_range":[min(lengths,default=0),max(lengths,default=0)],"dialogue_ratio":round(sum(len(WORD.findall(l)) for l in dialogue)/max(1,len(words)),3),
      "unique_ratio":round(len({w.casefold() for w in words})/max(1,len(words)),3),"repetitions":[{"word":w,"count":n} for w,n in repeated.most_common(15) if n>=3],
      "highlights":marks,"reading_minutes":round(len(words)/200,1)}
def style_dna(text,lang):
    m=analyze(text)
    if m["words"]<15:raise ValueError("Provide a sample of at least 15 words for a rhythm profile.")
    first=len(re.findall(r"\b(?:I|we|я|мы)\b",text,re.I));m["first_person_markers"]=first
    m["profile"]=(f"Ориентир по образцу ({m['words']} слов): средняя фраза {m['avg_sentence_words']} слов, диапазон {m['sentence_range'][0]}–{m['sentence_range'][1]}; "
      f"доля слов в абзацах с маркерами диалога {m['dialogue_ratio']:.0%}; маркеры первого лица: {first}. Сохранять контраст длины фраз. "
      "Это наблюдения, а не указание менять точку зрения. Не копировать фразы образца." if lang=="ru" else
      f"Sample guide ({m['words']} words): {m['avg_sentence_words']} words per sentence on average, range {m['sentence_range'][0]}–{m['sentence_range'][1]}; "
      f"{m['dialogue_ratio']:.0%} of words on dialogue-marked lines; {first} first-person pronouns. Keep the contrast in sentence length. "
      "These observations do not determine narrative POV. Do not copy the sample's phrases.")
    return m

