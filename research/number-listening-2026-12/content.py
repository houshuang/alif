"""What the page asks: items with an answer in digits and several ways of saying each."""
import random

from numbers_ar import everyday, formal, voice_end

VOICES = {
    "ar-SA-Zariyah": "Saudi Arabia", "ar-SA-Hamed": "Saudi Arabia", "ar-EG-Salma": "Egypt", "ar-EG-Shakir": "Egypt",
    "ar-JO-Sana": "Jordan", "ar-JO-Taim": "Jordan", "ar-LB-Layla": "Lebanon", "ar-LB-Rami": "Lebanon",
    "ar-SY-Amany": "Syria", "ar-SY-Laith": "Syria", "ar-QA-Moaz": "Qatar", "ar-QA-Amal": "Qatar",
    "ar-IQ-Bassel": "Iraq", "ar-MA-Mouna": "Morocco", "ar-MA-Jamal": "Morocco", "ar-AE-Fatima": "Emirates",
    "ar-AE-Hamdan": "Emirates", "ar-KW-Noura": "Kuwait", "ar-TN-Hedi": "Tunisia",
}
EVERYDAY, RELAXED, FORMAL = "everyday", "miyya", "with endings"

HUNDREDS = sorted({*range(100, 1000, 50), 101, 105, 110, 112, 115, 120, 125, 130, 140, 160, 170, 175, 180, 190, 199, 220, 225,
                   240, 256, 270, 275, 280, 299, 313, 320, 325, 365, 370, 375, 390, 420, 475, 480, 499, 530, 570, 580, 625,
                   640, 666, 680, 720, 747, 770, 780, 790, 812, 825, 870, 890, 911, 920, 970, 980, 990, 999})
BIG = [1000, 1100, 1500, 1700, 1900, 2000, 2500, 3000, 3500, 4000, 5000, 6000, 7000, 7500, 8000, 9000, 10000, 12000, 15000, 18000, 20000,
       25000, 30000, 35000, 40000, 45000, 50000, 60000, 65000, 70000, 75000, 80000, 90000, 100000, 120000, 150000, 200000, 250000,
       300000, 400000, 500000, 600000, 700000, 750000, 800000, 900000, 1000000, 1500000, 2000000, 2500000, 3000000, 5000000,
       7000000, 8000000, 9000000, 10000000, 12000000, 15000000, 20000000, 25000000, 40000000, 50000000, 70000000, 90000000,
       100000000, 150000000, 300000000, 1000000000, 2000000000, 3000000000, 8000000000]
MODERN = list(range(1900, 2031)) + [2035, 2040, 2045, 2050, 2100]
EARLIER = [570, 610, 622, 632, 636, 656, 661, 680, 711, 732, 750, 762, 786, 800, 850, 900, 909, 969, 1000, 1050, 1066, 1099, 1100, 1150,
           1171, 1187, 1198, 1200, 1250, 1258, 1260, 1291, 1300, 1325, 1348, 1350, 1377, 1400, 1406, 1453, 1492, 1500, 1516, 1517, 1550,
           1600, 1609, 1648, 1683, 1700, 1750, 1776, 1789, 1798, 1799, 1800, 1805, 1811, 1815, 1830, 1839, 1848, 1850, 1856, 1860, 1869,
           1871, 1876, 1881, 1882, 1885, 1889, 1890, 1892, 1895, 1897, 1898, 1899]

DECADE = {10: None, 20: "عِشْرِين", 30: "ثَلَاثِين", 40: "أَرْبَعِين", 50: "خَمْسِين", 60: "سِتِّين", 70: "سَبْعِين", 80: "ثَمَانِين", 90: "تِسْعِين"}
DECADE_AL = {20: "العِشْرِين", 30: "الثَّلَاثِين", 40: "الأَرْبَعِين", 50: "الخَمْسِين", 60: "السِّتِّين", 70: "السَّبْعِين", 80: "الثَّمَانِين", 90: "التِّسْعِين"}
ORD = {1: "الأَوَّلِ", 2: "الثَّانِي", 3: "الثَّالِثِ", 4: "الرَّابِعِ", 5: "الخَامِسِ", 6: "السَّادِسِ", 7: "السَّابِعِ", 8: "الثَّامِنِ", 9: "التَّاسِعِ", 10: "العَاشِرِ",
       11: "الحَادِيَ عَشَرَ", 12: "الثَّانِيَ عَشَرَ", 13: "الثَّالِثَ عَشَرَ", 14: "الرَّابِعَ عَشَرَ", 15: "الخَامِسَ عَشَرَ", 16: "السَّادِسَ عَشَرَ",
       17: "السَّابِعَ عَشَرَ", 18: "الثَّامِنَ عَشَرَ", 19: "التَّاسِعَ عَشَرَ", 20: "العِشْرِينَ", 21: "الحَادِي وَالعِشْرِينَ"}

# {m}/{f} year in the genitive with masculine/feminine units, {e} everyday, {v} relaxed, {n} a count before a noun
YEAR_SENTENCES = [
    ("وُلِدَ الكَاتِبُ فِي القَاهِرَةِ عَامَ {m}", "The writer was born in Cairo in {}", [1911, 1929, 1938, 1947]),
    ("تَأَسَّسَتِ الجَامِعَةُ سَنَةَ {f}", "The university was founded in {}", [1908, 1923, 1957, 1974]),
    ("اِنْتَهَتِ الحَرْبُ فِي خَرِيفِ عَامِ {m}", "The war ended in the autumn of {}", [1918, 1945, 1973, 1990]),
    ("صَدَرَتِ الرِّوَايَةُ لِأَوَّلِ مَرَّةٍ سَنَةَ {f}", "The novel first came out in {}", [1956, 1963, 1979, 1997]),
    ("هَاجَرَتْ عَائِلَتُهُ إِلَى بَيْرُوتَ عَامَ {m}", "His family emigrated to Beirut in {}", [1936, 1948, 1967, 1975]),
    ("مُنْذُ عَامِ {m} تَغَيَّرَ كُلُّ شَيْءٍ", "Since {} everything has changed", [1989, 2001, 2011, 2020]),
    ("فِي سَنَةِ {e} كُنْتُ طَالِباً فِي الجَامِعَةِ", "In {} I was a student at the university", [1987, 1994, 1999, 2004]),
    ("بَدَأْتُ هٰذَا العَمَلَ فِي {v}", "I started this work in {}", [1998, 2007, 2016, 2019]),
    ("وَقَعَ الزِّلْزَالُ فِي الخَامِسَ عَشَرَ مِنْ مَايُو عَامَ {m}", "The earthquake struck on 15 May {}", [1927, 1960, 1992, 2023]),
    ("اُفْتُتِحَ المَتْحَفُ فِي الثَّالِثِ مِنْ يُونْيُو سَنَةَ {f}", "The museum opened on 3 June {}", [1902, 1935, 1988, 2017]),
    ("بِحُلُولِ عَامِ {m} سَيَتَضَاعَفُ عَدَدُ السُّكَّانِ", "By {} the population will have doubled", [2030, 2035, 2040, 2050]),
    ("نَتَوَقَّعُ نَتَائِجَ أَفْضَلَ فِي عَامِ {m}", "We expect better results in {}", [2024, 2025, 2026, 2027]),
    ("سَقَطَتِ المَدِينَةُ سَنَةَ {f}", "The city fell in {}", [1187, 1258, 1453, 1492]),
    ("بُنِيَ هٰذَا المَسْجِدُ عَامَ {m} لِلْمِيلَادِ", "This mosque was built in {} CE", [705, 785, 970, 1200]),
    ("تُوُفِّيَ العَالِمُ فِي دِمَشْقَ سَنَةَ {f}", "The scholar died in Damascus in {}", [1111, 1233, 1328, 1406]),
    ("وَصَلَ الأُسْطُولُ إِلَى الإِسْكَنْدَرِيَّةِ عَامَ {m}", "The fleet reached Alexandria in {}", [1517, 1798, 1840, 1882]),
]
RANGE_SENTENCES = [
    ("عَاشَ الشَّاعِرُ بَيْنَ عَامِ {m} وَعَامِ {m}", "The poet lived between {} and {}", [(1869, 1932), (1926, 1964), (1941, 2008), (915, 965)]),
    ("اِمْتَدَّتِ الحَرْبُ مِنْ عَامِ {m} إِلَى عَامِ {m}", "The war lasted from {} to {}", [(1914, 1918), (1939, 1945), (1975, 1990), (1980, 1988)]),
    ("حَكَمَ المَلِكُ مِنْ سَنَةِ {f} حَتَّى سَنَةِ {f}", "The king ruled from {} to {}", [(1952, 1999), (1922, 1936), (786, 809), (1171, 1193)]),
]
COUNT_SENTENCES = [
    ("كَانَ عُمْرُهُ {n} عَامْ عِنْدَمَا تَرَكَ البِلَادَ", "He was {} when he left the country", [17, 23, 35, 48]),
    ("يَبْعُدُ البَيْتُ {n} كِيلُومِتْرْ عَنِ المَدِينَةِ", "The house is {} kilometres from the city", [15, 56, 120, 150]),
    ("دَفَعْتُ {n} دُولَارْ فَقَطْ", "I paid only {} dollars", [25, 79, 180, 350]),
    ("حَضَرَ المُؤْتَمَرَ أَكْثَرُ مِنْ {n} شَخْصْ", "More than {} people attended the conference", [75, 250, 400, 1500]),
    ("اِرْتَفَعَتِ الأَسْعَارُ بِنِسْبَةِ {n} بِالمِئَةِ", "Prices rose by {} percent", [12, 18, 30, 65]),
    ("يَعِيشُ فِي المَدِينَةِ نَحْوَ {n} نَسَمَهْ", "About {} people live in the city", [90000, 150000, 700000, 3000000]),
    ("اِسْتَمَرَّتِ الرِّحْلَةُ {n} يَوْمْ", "The journey lasted {} days", [14, 28, 40, 99]),
    ("فَقَدَ {n} عَامِلْ وَظَائِفَهُمْ هٰذَا العَامَ", "{} workers lost their jobs this year", [300, 850, 4000, 12000]),
]


def shown(text: str) -> str:
    """The marks that only steer the voice, off the screen text."""
    return text.replace("عَامْ", "عَام").replace("نَسَمَهْ", "نَسَمَة").rstrip("ْ") if text.endswith("ْ") else \
        text.replace("عَامْ", "عَام").replace("نَسَمَهْ", "نَسَمَة").replace("مِتْرْ", "مِتْر").replace("دُولَارْ", "دُولَار").replace("عَامِلْ", "عَامِل")


def ordinal(n: int) -> str:
    return f"{n}{'th' if 10 < n < 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def drop_endings(phrase: str) -> tuple[str, str]:
    words = [w.rstrip("َِ") for w in phrase.split()]
    return " ".join(words), " ".join(w if w[-1] in "اىويْ" else w + "ْ" for w in words)


def build_items() -> list[dict]:
    items: list[dict] = []

    def add(group: str, answer: str, show: str, says: list[tuple[str, str, str]], voices: int = 1, **extra) -> None:
        item_id = f"{group}:{answer}" + (f":{extra.pop('key')}" if "key" in extra else "")
        rng = random.Random(item_id)
        pool = rng.sample(list(VOICES), len(says) * voices)
        clips = [(pool.pop(), style, text, voiced) for style, text, voiced in says for _ in range(voices)]
        rng.shuffle(clips)
        items.append({"id": item_id, "g": group, "a": answer, "s": show, "clips": clips, **extra})

    def number_says(n: int) -> list[tuple[str, str, str]]:
        says = [(EVERYDAY, *everyday(n)), (EVERYDAY, *everyday(n))]
        if "مِئَ" in says[0][1]:
            says.append((RELAXED, *everyday(n, True)))
        if n in (1_500_000, 2_500_000):
            half = {1_500_000: "مِلْيُون وَنِصْف", 2_500_000: "مِلْيُونَيْن وَنِصْف"}[n]
            says = [(EVERYDAY, half, half.replace("ن وَ", "نْ وَ") + "ْ"), *says[1:]]
        if n < 10**6:
            says.append((FORMAL, *formal(n)))
        if n in (*range(20, 100, 10), 1000):  # alone and closed with a sukun these were heard cut short (sabʿīn as sabʿ)
            says = [(style, text, text.rstrip("\u064e\u064c") + ("" if n == 1000 else ".")) for style, text, _ in says]
        return says

    for n in range(1, 100):
        add("n99", str(n), str(n), number_says(n), w=1 if n < 11 else 2)
    for n in HUNDREDS:
        add("n999", str(n), str(n), number_says(n), w=2 if n % 50 == 0 else 1)
    for n in BIG:
        add("big", str(n), f"{n:,}", number_says(n))

    def year_says(y: int) -> list[tuple[str, str, str]]:
        m, f = formal(y, "gen"), formal(y, "gen", True)
        says = [(EVERYDAY, *everyday(y)), (FORMAL, "عَامَ " + m[0], "عَامَ " + m[1]), (FORMAL, "سَنَةَ " + f[0], "سَنَةَ " + f[1])]
        loose = everyday(y, True)
        says.append((RELAXED if loose[0] != says[0][1] else EVERYDAY, "سَنَة " + loose[0], "سَنَةْ " + loose[1]))
        return says

    for y in MODERN:
        add("y20", str(y), str(y), year_says(y), w=3 if y in range(2015, 2031) else 2 if y >= 1945 else 1)
    for y in EARLIER:
        add("yold", str(y), str(y), year_says(y), w=2 if y % 100 == 0 else 1)

    for d in range(20, 100, 10):
        iyyat, at = DECADE_AL[d] + "ِيَّات", DECADE_AL[d] + "َات"
        add("dec", str(d), f"{d}s", [(EVERYDAY, w, v + "ْ") for w, v in
            ((iyyat, iyyat), ("فِي " + iyyat, "فِي " + iyyat), (at, at), ("فِي " + at, "فِي " + at))], suffix="s", w=2)
    for century, start in ((18, 1700), (19, 1800), (20, 1900), (21, 2000)):
        for d in range(0, 100, 10):
            if century == 18 and d < 50 or century == 21 and d > 20:
                continue
            base = (f"{DECADE[d]}ِيَّاتِ" if d >= 20 else "العَقْدِ " + ("الثَّانِي" if d else "الأَوَّلِ") + " مِنَ") + " القَرْنِ "
            says = [(FORMAL, t := "فِي " + base + ORD[century], voice_end(t))]
            says.append((EVERYDAY, *drop_endings(("فِي " if d < 20 else "") + base + ORD[century])) if d < 20 else
                        (FORMAL, t := "خِلَالَ " + base + ORD[century], voice_end(t)))
            if century == 20 and d >= 20:
                says.append((FORMAL, t := "مُنْذُ " + base + "المَاضِي", t))
                says.append((EVERYDAY, *drop_endings(base.replace("ِيَّاتِ", "َاتِ") + "المَاضِي")))
            add("dec", str(century * 100 - 100 + d), f"{century * 100 - 100 + d}s", says, suffix="s", w=3 if century == 20 and d >= 50 else 1)

    for c in range(1, 22):
        full = "القَرْنِ " + ORD[c]
        says = [(FORMAL, t := "فِي " + full, voice_end(t)), (EVERYDAY, *drop_endings(full)), (FORMAL, full + " المِيلَادِيِّ", full + " المِيلَادِيّ")]
        add("cen", str(c), f"{ordinal(c)} century", says, suffix=" century", note=f"{c * 100 - 99}–{c * 100}", w=2 if c in (7, 12, 18, 19, 20, 21) else 1)
        if c <= 10:
            t = "فِي " + full + " قَبْلَ المِيلَادِ"
            add("cen", str(c), f"{ordinal(c)} century BC", [(FORMAL, t, voice_end(t))], voices=2, suffix=" century BC",
                note=f"{c * 100}–{c * 100 - 99} BC", key="bc", w=1)

    def spoken(slot: str, n: int) -> tuple[str, str]:
        if slot == "m":
            return formal(n, "gen")[0], formal(n, "gen")[0]
        if slot == "f":
            return formal(n, "gen", True)[0], formal(n, "gen", True)[0]
        return everyday(n, relaxed=slot == "v", counted=slot == "n")

    for templates in (YEAR_SENTENCES, RANGE_SENTENCES, COUNT_SENTENCES):
        for t_index, (arabic, english, values) in enumerate(templates):
            for value in values:
                pair = value if isinstance(value, tuple) else (value,)
                text = voiced = arabic
                for n in pair:
                    at = text.index("{")
                    slot = text[at + 1]
                    a, v = spoken(slot, n)
                    text = text.replace("{" + slot + "}", a, 1)
                    voiced = voiced.replace("{" + slot + "}", v, 1)
                if voiced[-1] != "ْ":
                    voiced = voice_end(voiced)
                show = [f"{n:,}" if slot == "n" else str(n) for n in pair]
                text = shown(text).replace("وَاِ", "وَا")
                add("sen", "".join(map(str, pair)), "–".join(show), [("", text, voiced.replace("وَاِ", "وَا"))], voices=2,
                    en=english.format(*show), key=f"{arabic[:12]}{t_index}", w=1, **({"cut": len(str(pair[0]))} if len(pair) == 2 else {}))
    return items
