import re, unicodedata
HARAKAT = "ًٌٍَُِّْ"

def strip_marks(w): return "".join(c for c in w if c not in HARAKAT and c != "ٰ")
def words(t):
    t = unicodedata.normalize("NFC", t)
    t = re.sub(r"[^؀-ۿ\s]", " ", t)
    t = re.sub(r"[،؛؟]", " ", t)
    return [w for w in t.split() if strip_marks(w)]
def marks_by_letter(w):
    out, cur = [], None
    for c in w:
        if c in HARAKAT:
            if cur is not None: out[-1][1] += c
        else:
            out.append([c, ""]); cur = c
    return [(l, "".join(sorted(m.replace("ْ", "")))) for l, m in out]  # ignore sukun differences

def compare(ref, hyp):
    """Word-aligned by consonant skeleton. Returns per-word results, skipping the sentence-final word's last vowel."""
    rw, hw = words(ref), words(hyp)
    res = []
    hs = [strip_marks(w) for w in hw]
    j = 0
    for i, w in enumerate(rw):
        sk = strip_marks(w)
        k = next((x for x in range(j, min(j + 3, len(hs))) if hs[x] == sk), None)
        if k is None:
            res.append({"ref": w, "hyp": None, "skeleton_ok": False}); continue
        j = k + 1
        rm, hm = marks_by_letter(w), marks_by_letter(hw[k])
        rm_t = [m for _, m in rm]; hm_t = [m for _, m in hm]
        internal_ok = rm_t[:-1] == hm_t[:-1]
        final_ok = rm_t[-1:] == hm_t[-1:]
        res.append({"ref": w, "hyp": hw[k], "skeleton_ok": True, "internal_ok": internal_ok,
                    "final_ok": final_ok, "is_last": i == len(rw) - 1})
    return res

def corrupt(text, rng):
    """Swap case endings on two non-final words (u<->a) and flip one internal fatha->kasra, to test whether the judge listens."""
    ws = text.split()
    idx = [i for i, w in enumerate(ws[:-1]) if re.search("[َُِ]$", strip_punct(w))]
    rng.shuffle(idx)
    changed = []
    for i in idx[:2]:
        w = ws[i]
        m = re.search("([َُِ])([^؀-ۿ]*)$", w)
        new = {"َ": "ُ", "ُ": "َ", "ِ": "َ"}[m.group(1)]
        ws[i] = w[: m.start(1)] + new + w[m.end(1):]
        changed.append(i)
    return " ".join(ws), changed
def strip_punct(w): return re.sub(r"[^؀-ۿ]", "", w)

