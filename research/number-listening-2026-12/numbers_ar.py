"""Arabic number words in the three ways a listener meets them.

everyday  no case endings, oblique tens (sitta wa-khamsīn), as most speakers say numbers
relaxed   everyday with miyya for miʾa
formal    case endings; nominative for plain numbers, genitive after عام / سنة

Every word is a (shown, voiced) pair: the Edge voices read ة as -at unless it is sent as هْ.
"""
import re

SUKUN = "ْ"

M = {1: "وَاحِد", 2: "اِثْنَيْن", 3: "ثَلَاثَة", 4: "أَرْبَعَة", 5: "خَمْسَة", 6: "سِتَّة", 7: "سَبْعَة", 8: "ثَمَانِيَة", 9: "تِسْعَة", 10: "عَشَرَة"}
TENS = {2: "عِشْر", 3: "ثَلَاث", 4: "أَرْبَع", 5: "خَمْس", 6: "سِتّ", 7: "سَبْع", 8: "ثَمَان", 9: "تِسْع"}
F = {3: "ثَلَاث", 4: "أَرْبَع", 5: "خَمْس", 6: "سِتّ", 7: "سَبْع", 8: "ثَمَانِي", 9: "تِسْع"}
HUNDREDS = {3: "ثَلَاثُمِئَة", 4: "أَرْبَعُمِئَة", 5: "خَمْسُمِئَة", 6: "سِتُّمِئَة", 7: "سَبْعُمِئَة", 8: "ثَمَانِمِئَة", 9: "تِسْعُمِئَة"}


def _chunks(n: int) -> list[tuple[int, int]]:
    """(count, unit) groups, largest first: 1949 -> [(1, 1000), (949, 1)]."""
    out = []
    for unit in (10**9, 10**6, 1000):
        if n >= unit:
            out.append((n // unit, unit))
            n %= unit
    if n:
        out.append((n, 1))
    return out


def everyday(n: int, relaxed: bool = False, counted: bool = False) -> tuple[str, str]:
    """counted: a noun follows, so a final miʾa is said miʾat and 200 loses its n."""
    parts: list[tuple[str, str]] = []

    def plain(word: str, joined: bool = False) -> tuple[str, str]:
        if word.endswith("ة"):
            return word, word[:-1] + ("ة" if joined else "ه") + SUKUN
        return word, word + SUKUN if word[-1] not in "اىويَْ" else word

    def below_1000(k: int, joined: bool) -> None:
        h, r = divmod(k, 100)
        if h:
            end = joined and not r
            if h == 1:
                word = "مِئَة"
            elif h == 2:
                word = "مِئَتَي" + SUKUN if end else "مِئَتَيْن"
            else:
                word = HUNDREDS[h]
            if relaxed:
                word = (word.replace("مِئَتَي", "مِيتَي").replace("مِئَة", "مِيَّة"))
            parts.append(plain(word, end))
        if 0 < r <= 10:
            parts.append(plain(M[r], joined))
        elif r == 11:
            parts.append(("أَحَدَ عَشَر", "أَحَدَ عَشَرْ"))
        elif r == 12:
            parts.append(("اِثْنَا عَشَر", "اِثْنَا عَشَرْ"))
        elif 12 < r < 20:
            w = M[r - 10] + "َ عَشَر"
            parts.append((w, w + SUKUN))
        elif r:
            t, u = divmod(r, 10)
            if u:
                parts.append(plain(M[u]))
            parts.append(plain(TENS[t] + "ِين"))

    for count, unit in _chunks(n):
        if unit == 1:
            below_1000(count, counted)
            continue
        one, two, plural = {1000: ("أَلْف", "أَلْفَيْن", "آلَاف"), 10**6: ("مِلْيُون", "مِلْيُونَيْن", "مَلَايِين"),
                            10**9: ("مِلْيَار", "مِلْيَارَيْن", "مِلْيَارَات")}[unit]
        if count == 1:
            parts.append(plain(one))
        elif count == 2:
            parts.append(plain(two))
        else:
            below_1000(count, True)
            noun = plural if 3 <= count % 100 <= 10 else one
            shown, voiced = parts[-1]
            parts[-1] = (f"{shown} {noun}", f"{voiced} {noun}{SUKUN}")
    return tuple(" وَ".join(p[i] for p in parts).replace("وَاِ", "وَا") for i in (0, 1))


def formal(n: int, case: str = "nom", fem: bool = False) -> tuple[str, str]:
    """Full endings. case nom/gen; fem: the units agree with a feminine noun (سنة)."""
    nom = case == "nom"
    v, tan = ("ُ", "ٌ") if nom else ("ِ", "ٍ")
    parts: list[str] = []

    def below_1000(k: int, joined: bool, feminine: bool) -> None:
        h, r = divmod(k, 100)
        if h:
            end = joined and not r
            if h == 1:
                parts.append("مِئَة" + (v if end else tan))
            elif h == 2:
                parts.append({(True, True): "مِئَتَا", (True, False): "مِئَتَانِ", (False, True): "مِئَتَيْ", (False, False): "مِئَتَيْنِ"}[nom, end])
            else:
                word = HUNDREDS[h]
                if not nom and h != 8:
                    word = re.sub("\u064f(\u0651?)مِئ", "\u0650\\1مِئ", word)
                parts.append(word + ("ِ" if end else "ٍ"))
        if not r:
            return
        t, u = divmod(r, 10)
        if r <= 10:
            if r == 1:
                parts.append(("وَاحِدَة" if feminine else "وَاحِد") + tan)
            elif r == 2:
                stem = "اِثْنَت" if feminine else "اِثْن"
                parts.append(stem + ("َانِ" if nom else "َيْنِ"))
            elif feminine:
                parts.append("ثَمَانٍ" if r == 8 else "عَشْر" + tan if r == 10 else F[r] + tan)
            else:
                parts.append(M[r] + (v if joined else tan))
        elif r < 20:
            if u == 1:
                parts.append("إِحْدَى عَشْرَةَ" if feminine else "أَحَدَ عَشَرَ")
            elif u == 2:
                stem = ("اِثْنَت" if feminine else "اِثْن") + ("َا" if nom else "َيْ")
                parts.append(stem + (" عَشْرَةَ" if feminine else " عَشَرَ"))
            else:
                parts.append((F[u] + ("" if u == 8 else "") + "َ عَشْرَةَ") if feminine else M[u] + "َ عَشَرَ")
        else:
            if u == 1:
                parts.append("إِحْدَى" if feminine else "وَاحِد" + tan)
            elif u == 2:
                parts.append(("اِثْنَت" if feminine else "اِثْن") + ("َانِ" if nom else "َيْنِ"))
            elif u:
                parts.append(("ثَمَانٍ" if u == 8 else F[u] + tan) if feminine else M[u] + tan)
            parts.append(TENS[t] + ("ُونَ" if nom else "ِينَ"))

    for count, unit in _chunks(n):
        if unit == 1:
            below_1000(count, False, fem)
            continue
        if unit != 1000:
            raise ValueError("formal() covers numbers below a million")
        if count == 1:
            parts.append("أَلْف" + tan)
        elif count == 2:
            parts.append("أَلْفَانِ" if nom else "أَلْفَيْنِ")
        else:
            below_1000(count, True, False)
            few = 3 <= count % 100 <= 10
            noun = "آلَافٍ" if few else "أَلْفٍ" if count % 100 == 0 else "أَلْفاً"
            parts[-1] += " " + noun
    text = " وَ".join(parts).replace("وَاِ", "وَا")
    return text, voice_end(text)


def voice_end(text: str) -> str:
    """Pause form of the last word."""
    base = text.rstrip("ًٌٍَُِّْ")
    if text.endswith("اً"):
        return text
    if base.endswith("ة"):
        return base[:-1] + "ه" + SUKUN
    if base.endswith("ثَمَان"):
        return base + "ِي"
    shadda = "ّ" in text[len(base):]
    return base + ("ّ" if shadda else "") + (SUKUN if base[-1] not in "اىوي" else "")


def pieces(n: int) -> list[tuple[str, str]]:
    """The everyday form cut at each "and", with what each piece is worth: 56 -> 6, 50."""
    values: list[str] = []
    for count, unit in _chunks(n):
        if unit > 1 and count <= 2:
            values.append(f"{count * unit:,}")
            continue
        h, r = divmod(count, 100)
        group = [h * 100] if h else []
        group += [r] if 0 < r < 20 else [x for x in (r % 10, r - r % 10) if x]
        values += [str(x) for x in group]
        if unit > 1:
            values.append({1000: "thousand", 10**6: "million", 10**9: "billion"}[unit])
    words: list[str] = []
    for k, part in enumerate(everyday(n)[0].split(" وَ")):
        number, _, noun = part.rpartition(" ")
        counted = number and noun.startswith(("أَلْف", "آلَاف", "مِلْي", "مَلَايِين"))
        words += [("وَ" if k else "") + (number if counted else part)] + ([noun] if counted else [])
    assert len(words) == len(values), (n, words, values)
    return list(zip(values, words))
