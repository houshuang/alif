"""Transliteration of the page's own vowelled number phrases (not general Arabic)."""
C = dict(zip("بتثجحخدذرزسشصضطظعغفقكلمنهويءأإئؤ", "b t th j ḥ kh d dh r z s sh ṣ ḍ ṭ ẓ ʿ gh f q k l m n h w y ʾ ʾ ʾ ʾ ʾ".split()))
V = {"َ": "a", "ُ": "u", "ِ": "i", "ً": "an", "ٌ": "un", "ٍ": "in"}
MARKS = set(V) | {"ّ", "ْ"}
COUNTED = ("آلَاف", "أَلْف", "مَلَايِين", "مِلْي")


def _word(w: str, joined: bool) -> str:
    out = ""
    i = 0
    while i < len(w):
        c = w[i]
        j = i + 1
        while j < len(w) and w[j] in MARKS:
            j += 1
        marks = w[i + 1:j]
        vowel = "".join(V.get(m, "") for m in marks)
        if c == "ا" and not marks or c == "ى":
            out = out[:-1] + "ā" if out.endswith("a") else out
        elif c == "ا":
            out += vowel
        elif c == "آ":
            out += "ā"
        elif c == "ة":
            out += "t" + vowel if vowel or joined else ""
        elif c in "وي" and not marks and out[-1:] == {"و": "u", "ي": "i"}[c]:
            out = out[:-1] + {"و": "ū", "ي": "ī"}[c]
        else:
            letter = "" if c in "أإ" and i == 0 else C[c]
            out += letter * (2 if "ّ" in marks else 1) + vowel
        i = j
    return out


def translit(text: str) -> str:
    words = text.split()
    out = []
    for k, w in enumerate(words):
        joined = any(n.startswith(COUNTED) for n in words[k + 1:k + 2])
        head = ""
        if w.startswith("وَ") and not w.startswith("وَاحِد"):
            head, w = "wa-", w[2:]
            if w[0] == "ا" and w[1] not in MARKS and not w.startswith("ال"):
                w = w[1:]
        if w.startswith("ال"):
            sun = "ّ" in w[3:5]
            rest = _word(w[2:], joined)
            if sun:
                letter = C[w[2]]
                out.append(head + "a" + letter + "-" + rest[len(letter):])
            else:
                out.append(head + "al-" + rest)
        else:
            out.append(head + _word(w, joined))
    return " ".join(out)
