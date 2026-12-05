import re
from app.services import listening_ladder as L

def current(item, style):
    t = L.speech_text(item, style); return t, t

FINAL = "ٌٍَُِ"
TAIL = re.compile("[^ء-ْٰ]+$")
def split_tail(tok):
    m = TAIL.search(tok); return (tok[:m.start()], m.group(0)) if m else (tok, "")

def pause_word(w):
    """A word before a pause: final vowel/-un/-in off, ة -> هْ, shadda + sukun; -an kept (not on ة)."""
    sh = w.endswith("ّ")
    if sh: w = w[:-1]
    marks = FINAL + ("ً" if w[-2:-1] == "ة" else "")
    if w and w[-1] in marks:
        w = w[:-1]
    if w.endswith("ة"): return w[:-1] + "هْ"
    if sh: return w + "ّْ"
    if w and w[-1] not in "ًْاىيو" and w[-1] not in "َُِ": w += "ْ"
    return w

def fix_tanwin(t):
    return t.replace("ًّا", "ّاً").replace("ًا", "اً")

def tokens(item):
    words = item.words_json; out = []; idx = 0
    for tok in item.arabic_text.split():
        info = None
        if re.search("[ء-ي]", tok):
            info = words[idx] if idx < len(words) else None; idx += 1
        out.append((tok, info))
    return out

def v1(item, style, liaison=True):
    toks = tokens(item); out = []
    for i, (tok, info) in enumerate(toks):
        w, tail = split_tail(tok)
        nxt = toks[i + 1][0] if i + 1 < len(toks) else ""
        at_pause = i == len(toks) - 1 or any(p in tail for p in "،؛.؟!:")
        if at_pause:
            w = pause_word(w)
        elif style == "spoken" and info and info.get("status") in ("firm", "known"):
            before_al = nxt.startswith("ال")
            if before_al and liaison:
                pass  # keep the vowel: fluent speakers link into al- (madīnatu l-quds, jahdi l-kabīr)
            else:
                d = L._drop_case(w, info.get("lemma_bare"))
                if d != w:
                    w = pause_word(w)
        out.append(w + tail)
    t = fix_tanwin(" ".join(out)); return t, t

def v1_noliaison(item, style): return v1(item, style, liaison=False)

SUN = set("تثدذرزسشصضطظلن")
HAMZA = set("ءأإؤئ")
SHORT = "َُِ"

def strip_final(w):
    while w and w[-1] in FINAL + "ًْ": w = w[:-1]
    return w

def pause2(w):
    """Last word before a pause. Measured: a sukun on an al- word makes the voice restart with ʾal-;
    leaving it bare gives a natural pause. ة -> هْ. Final hamza words stay as written."""
    base = w.rstrip("ّ" + FINAL + "ًْ")
    if base and base[-1] in HAMZA: return w
    if w.startswith("ال") or re.match("^[وفبلك]ِ?َ?ال", w):
        if strip_final(w.replace("ّ", "")).endswith("ة"):
            return pause_word(w)
        sh = w.endswith("ّ") or (len(w) > 1 and w[-2] == "ّ")
        b = strip_final(w.rstrip("ّ")); b = strip_final(b)
        return b + ("ّْ" if sh else "")
    return pause_word(w)

def keep_vowel(w, info):
    lemma = info.get("lemma_bare") or ""
    b = L._bare(w)
    if b.endswith("ك") and not L._bare(lemma).endswith("ك"): return True  # -ka / -ki: gender
    if w.rstrip(FINAL + "ً").endswith("ّ"): return True       # أَحَبَّ
    return False

def join_al(words):
    out = [words[0]]
    for w in words[1:]:
        prev = out[-1]
        if w.startswith("ال") and len(w) > 3 and prev and prev[-1] in SHORT:
            rest = w[2:] if w[2] in SUN else w[1:]
            out[-1] = prev + rest
        else:
            out.append(w)
    return out

def v2(item, style):
    toks = tokens(item); words = []; tails = []
    for i, (tok, info) in enumerate(toks):
        w, tail = split_tail(tok)
        nxt = toks[i + 1][0] if i + 1 < len(toks) else ""
        at_pause = i == len(toks) - 1 or any(p in tail for p in "،؛.؟!:")
        if at_pause:
            w = pause2(w)
        elif style == "spoken" and info and info.get("status") in ("firm", "known") and not nxt.startswith("ال") and not keep_vowel(w, info):
            if L._drop_case(w, info.get("lemma_bare")) != w:
                w = pause_word(w)
        words.append(w + tail)
    # join only across words with no punctuation between
    t = fix_tanwin(" ".join(join_al(words))); return t, t

def v3(item, style, join=False):
    toks = tokens(item); words = []
    for i, (tok, info) in enumerate(toks):
        w, tail = split_tail(tok)
        nxt = toks[i + 1][0] if i + 1 < len(toks) else ""
        at_pause = i == len(toks) - 1 or any(p in tail for p in "،؛.؟!:")
        if at_pause:
            w = pause2(w)
        elif style == "spoken" and info and info.get("status") in ("firm", "known") and not nxt.startswith("ال") and not keep_vowel(w, info):
            if L._drop_case(w, info.get("lemma_bare")) != w:
                w = pause_word(w)
        words.append(w + tail)
    t = fix_tanwin(" ".join(words)); return t, t

def is_al(w):
    return w.startswith("ال") or bool(re.match("^[وفبك]َ?ِ?ال|^لِل", w))

def v4(item, style):
    toks = tokens(item); words = []
    for i, (tok, info) in enumerate(toks):
        w, tail = split_tail(tok)
        nxt = toks[i + 1][0] if i + 1 < len(toks) else ""
        at_pause = i == len(toks) - 1 or any(p in tail for p in "،؛.؟!:")
        if at_pause:
            w = pause2(w)
        elif (style == "spoken" and info and info.get("status") in ("firm", "known") and not is_al(w)
              and not nxt.startswith("ال") and not keep_vowel(w, info)):
            if L._drop_case(w, info.get("lemma_bare")) != w:
                w = pause_word(w)
        words.append(w + tail)
    t = fix_tanwin(" ".join(words)); return t, t

def final(item, style):
    return v4(item, style)

def prod(item, style):
    t = L.speech_text(item, style); return t, t

def old(item, style):
    """Easy Listening text before PR #404."""
    if style != "spoken":
        return item.arabic_text, item.arabic_text
    words = item.words_json; out = []; idx = 0
    for tok in item.arabic_text.split():
        if re.search("[ء-ي]", tok):
            if idx < len(words) and words[idx].get("status") in ("firm", "known"):
                tok = L._drop_case(tok, words[idx].get("lemma_bare"))
            idx += 1
        out.append(tok)
    t = " ".join(out); return t, t


def raw(item, style):
    return item.arabic_text, item.arabic_text

def voice(item, style):
    from app.services.arabic_voice import for_voice
    t = for_voice(item.arabic_text); return t, t

def asis(item, style):
    """Expect what prod should sound like, but send the stored text without respelling
    (full style: the stored text; no-endings style: endings dropped as before PR #404)."""
    exp, _ = prod(item, style)
    return exp, old(item, style)[1]
