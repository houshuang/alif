"""Explanations for the quiz questions: how to work out the answer, and what the other answers would be."""
import re

from content import DOERS
from forms import english, form

# Verbs used only in the "Read the ending" quiz, for its comparisons; same shape as content.VERBS.
EXTRA_VERBS = {
    "see": {"past_en": "saw", "past": {
        "I": "رَأَيْ{d|تُ}", "you (man)": "رَأَيْ{d|تَ}", "you (woman)": "رَأَيْ{d|تِ}", "he": ("رَأَى", "رَآ"), "she": "رَأَ{d|تْ}", "we": "رَأَيْ{d|نَا}",
        "you (several)": ("رَأَيْ{d|تُمْ}", "رَأَيْ{d|تُمُو}"), "they": ("رَأَ{d|وْا}", "رَأَ{d|وْ}")}},
    "love": {"base_en": "love", "s_en": "loves", "present": {
        "I": "{d|أُ}حِبُّ", "you (man)": "{d|تُ}حِبُّ", "you (woman)": "{d|تُ}حِبِّ{d|ينَ}", "he": "{d|يُ}حِبُّ", "she": "{d|تُ}حِبُّ", "we": "{d|نُ}حِبُّ",
        "you (several)": "{d|تُ}حِبُّ{d|ونَ}", "they": "{d|يُ}حِبُّ{d|ونَ}"}},
}

RECEIVER = {
    "nobody": "Nothing is attached after the verb and its doer ending, so nobody receives.",
    "me": "ـني at the end is me. It always receives.",
    "you": "ـك at the end is you, receiving. As the doer it would be ـت.",
    "him": "ـه at the end is him. It always receives.",
    "her": "ـها at the end is her. It is never she.",
    "us": "ـنا at the end is us here, because the verb already has a doer without it.",
    "you (several)": "ـكم at the end is you (several), receiving. As the doer it would be ـتم.",
    "them": "ـهم at the end is them. It is never they.",
}
PRESENT = {
    "I": "Present: look at the first letter. أ is I.",
    "you": "Present: look at the first letter. تـ is you or she, and ـين at the end makes it one woman being spoken to.",
    "he": "Present: look at the first letter. يـ is he or they. There is no ـون after the verb, so he.",
    "we": "Present: look at the first letter. نـ is always we, and needs no plural ending.",
    "you (several)": "Present: ـون says plural, the first letter says which. تـ is you (several). يـ would be they.",
    "they": "Present: ـون says plural, the first letter says which. يـ is they. تـ would be you (several).",
}


def past(verb: str, doer: str, receiver: str) -> str:
    joined = receiver != "nobody"
    if doer == "they":
        return ("Past: look at the ending. و is they. The other plurals have their own letter: ـنا is we, ـتم is you (several)." +
                (" Alone it is written ـوا, and the alif goes when something is attached." if joined else ""))
    if doer == "you (several)":
        return ("Past: look at the ending. ـتم is you (several)." +
                (" Before an attached pronoun it becomes ـتمو. That و is only a link, so look for the ت before you read و as they." if joined else ""))
    if doer == "we":
        return "Past: look at the ending. ـنا is we. The other plurals are ـتم for you (several) and ـوا for they."
    if doer == "he":
        return "Past: take off the attached pronoun and only the bare verb is left, with no doer ending. That is he. I, you and she would all have a ـت."
    if doer == "she":
        return "Past: ـت can be she, I or you. " + (
            "The middle is still full (زار), so she. I and you have the short زرت." if verb == "visit"
            else "There is no ي (رأت), so she. I and you have رأيت.")
    return "Past: ـت can be I, you or she, and the mark decides. ـتُ is I, ـتَ is you, ـتْ is she. Without marks, the sentence tells you."


COMPARE = {  # doers that are easy to take for this one
    "they": ["we", "you (several)", "he"], "we": ["you (several)", "they", "he"], "you (several)": ["they", "we", "I"],
    "he": ["they", "she", "we"], "she": ["he", "I", "they"], "I": ["she", "we", "you (man)"], "you": ["you (several)", "she", "they"],
}


def verb_of(markup: str) -> str:
    letters = re.sub("[^\u0621-\u064a]", "", markup)
    return next((v for sign, v in {"رأ": "see", "رآ": "see", "حب": "love", "سم": "hear"}.items() if sign in letters), "visit")


def ending(markup: str, tense: str, doer: str, receiver: str, note: str | None) -> tuple[list[str], list[tuple[str, str]]]:
    """Steps and comparisons for one "Read the ending" form."""
    verb = verb_of(markup)
    steps = [RECEIVER[receiver], past(verb, doer, receiver) if tense == "past" else PRESENT[doer]]
    if note and (doer == "we" or receiver == "us"):
        steps.append(note)
    own = {"you": "you (woman)"}.get(doer, doer)
    order = COMPARE[doer] + [d for d in DOERS if d not in COMPARE[doer]]
    rows = [(d, receiver) for d in order if d != own]
    if receiver == "us":
        rows = [("we", "nobody")] + rows
    if doer == "we" and receiver == "nobody":
        rows = [("he", "us")] + rows
    out: dict[str, str] = {}
    for d, r in rows:
        if (f := form(verb, tense, d, r)):  # in the present, she and you (man) are one form
            out[f] = f"{out[f]} / {english(verb, tense, d, r)}" if f in out else english(verb, tense, d, r)
    return steps, list(out.items())


def waw(vowelled: str) -> str:
    """What the mark before the و says, for the "How is it said?" questions."""
    letters = [m.start() for m in re.finditer("و", vowelled)]
    i = letters[-1]
    if vowelled[i + 1:i + 2] in ("\u064e", "\u064f", "\u0650"):
        return "Look at the و: it has a vowel of its own, so it is a real w."
    before = vowelled[i - 1]
    if before == "\u064e":
        return "Look at the letter before the و: it has a, and a + و is aw."
    return "Look at the letter before the و: it has u, and u + و is one long ū, with no w."


# Arabic for the three wrong options of each sentence, in the order of the options.
SENTENCES = [s.split(" | ") for s in """زُرْنَا جَدِّي | زَارَهُمْ جَدِّي | زَارُوا جَدِّي
زَارَنَا الطَّبِيبُ | زَارَنِي الطَّبِيبُ | زَارُوا الطَّبِيبَ
سَأَلَ أُخْتَهُ عَنِ الْكِتَابِ | سَأَلَتْ أُخْتَهُ عَنِ الْكِتَابِ | سَأَلُوا أُخْتَهُ عَنِ الْكِتَابِ
سَأَلَتْهُ أُخْتُهُ عَنِ الْكِتَابِ | سَأَلَهَا عَنْ كِتَابِهِ | سَأَلَتْهُمْ أُخْتُهُ عَنِ الْكِتَابِ
يُحِبُّ أَوْلَادَهُ | يُحِبُّونَ أَوْلَادَهُ | يُحِبُّهُ وَلَدُهُ
تَرَكُوا أَبَاهُمْ فِي الْبَيْتِ | تَرَكَ أَبَاهُمْ فِي الْبَيْتِ | تَرَكَهُ أَبُوهُمْ فِي الْبَيْتِ
سَاعَدُوا الطُّلَّابَ | سَاعَدَ الطُّلَّابَ | سَاعَدَهُ الطُّلَّابُ
سَاعَدَهُمُ الطُّلَّابُ | سَاعَدَنَا الطُّلَّابُ | سَاعَدْتُمُ الطُّلَّابَ
سَمِعْتُمُ الْجِيرَانَ | سَمِعَهُمُ الْجِيرَانُ | سَمِعُوا الْجِيرَانَ
سَمِعَكُمُ الْجِيرَانُ | سَمِعُوا الْجِيرَانَ | سَمِعْنَا الْجِيرَانَ
تَعْرِفُ كُلَّ النَّاسِ | يَعْرِفُ كُلَّ النَّاسِ | يَعْرِفُهُ كُلُّ النَّاسِ
يَعْرِفُهَا كُلُّ النَّاسِ | يَعْرِفُونَ كُلَّ النَّاسِ | يَعْرِفُهُ كُلُّ النَّاسِ
سَأَلْنَا الْمُعَلِّمَةَ | سَأَلَتْهُمُ الْمُعَلِّمَةُ | سَأَلَتِ الْمُعَلِّمَةَ
سَأَلَتْنَا الْمُعَلِّمَةُ | سَأَلُوا الْمُعَلِّمَةَ | سَأَلَتْنِي الْمُعَلِّمَةُ
قُلْنَا لِأَبِي الْحَقِيقَةَ | قَالَ لِأَبِي الْحَقِيقَةَ | قَالَ لَهُمْ أَبِي الْحَقِيقَةَ
قَالَ لَنَا أَبِي الْحَقِيقَةَ | قَالُوا لِأَبِي الْحَقِيقَةَ | قَالَ لِي أَبِي الْحَقِيقَةَ
تَحَدَّثْنَا مَعَ الْأَبِ | تَحَدَّثَ مَعَهُمُ الْأَبُ | تَحَدَّثُوا مَعَ الْأَبِ
تَحَدَّثَ مَعَنَا الْأَبُ | تَحَدَّثُوا مَعَ الْأَبِ | تَحَدَّثَ مَعِي الْأَبُ
الرَّجُلُ الَّذِي زُرْتُهُ | الرَّجُلُ الَّذِي زَارَنَا | الرَّجُلُ الَّذِي زَارُوهُ
الرَّجُلُ الَّذِي زَارَنِي | الرَّجُلُ الَّذِي زَارَهُ | الرَّجُلُ الَّذِي زَارَهُ
رَأَيْنَا الْأَوْلَادَ فِي السُّوقِ | رَآنَا الْوَلَدُ فِي السُّوقِ | رَآهُ الْأَوْلَادُ فِي السُّوقِ
رَآنَا الْأَوْلَادُ فِي السُّوقِ | رَأَوُا الْأَوْلَادَ فِي السُّوقِ | رَأَيْنَا الْوَلَدَ فِي السُّوقِ
سَيَزُورُونَنَا غَدًا | سَأَزُورُهُمْ غَدًا | سَنَزُورُكُمْ غَدًا
سَنَزُورُهُمْ غَدًا | سَيَزُورُنَا غَدًا | سَتَزُورُونَنَا غَدًا""".split("\n")]
HIM_HIS = [s.split(" | ") for s in """تَرَكَ أَبَاهُ فِي الْبَيْتِ | تَرَكَهُ الْأَبُ فِي الْبَيْتِ | تَرَكَهَا أَبُوهُ فِي الْبَيْتِ
تَرَكَهُ أَبُوهُ فِي الْبَيْتِ | تَرَكَهُ فِي الْبَيْتِ | تَرَكَهُمْ أَبُوهُ فِي الْبَيْتِ
سَاعَدَ أَخَاهُ | سَاعَدَهُ الْأَخُ | سَاعَدَ أَخَاهَا
سَاعَدَهُ أَخُوهُ | سَاعَدَنَا أَخُوهُ | سَاعَدَهُ
سَاعَدَ الطَّبِيبَ | سَاعَدَهُ طَبِيبُهُ | سَاعَدَ طَبِيبَهُ
زَارَ أُخْتَهُ أَمْسِ | زَارَتْهُ الْأُخْتُ أَمْسِ | زَارَتْ أُخْتَهُ أَمْسِ
زَارَتْهُ أُخْتُهُ أَمْسِ | زَارَهَا أَمْسِ | زَارَتْهُمْ أُخْتُهُ أَمْسِ
يُحِبُّ أَصْدِقَاءَهُ | يُحِبُّهُ الْأَصْدِقَاءُ | يُحِبُّهُ صَدِيقُهُ
يُحِبُّهُ أَصْدِقَاؤُهُ | يُحِبُّونَ أَصْدِقَاءَهُ | يُحِبُّ صَدِيقَهُ
يَعْرِفُ جِيرَانَهُ | يَعْرِفُهُ الْجِيرَانُ | يَعْرِفُهَا جِيرَانُهُ
يَعْرِفُهُ جِيرَانُهُ | يَعْرِفُهُ | يَعْرِفُونَ جِيرَانَهُ
سَمِعَتْ أَبَاهَا | سَمِعَهُ أَبُوهَا | سَمِعَ أَبَاهَا
سَمِعَهَا أَبُوهَا | سَمِعَ أَبَاهَا | سَمِعَتْهَا
رَأَوْا أَبَاهُمْ فِي السُّوقِ | رَآهُ أَبُوهُمْ فِي السُّوقِ | رَأَى أَبَاهُمْ فِي السُّوقِ
رَآهُمْ أَبُوهُمْ فِي السُّوقِ | رَأَى أَبَاهُمْ فِي السُّوقِ | رَأَوْهُمْ فِي السُّوقِ
سَأَلَهُ أَخُوهَا | سَأَلَتْ أَخَاهُ | سَأَلَ أَخَاهَا
زُرْنَا أَبَاهُ | زَارَهُ أَبُونَا | زَارَ أَبَانَا
زَارَنَا أَبُوهُ | زُرْنَاهُ | زَارَهُ أَبُونَا""".split("\n")]

HEAR = {  # what to listen for
    "كَتَبَ": "It stops on the b, with no ending: he.", "كَتَبُوا": "It ends in a long ū: they.",
    "كَتَبَا": "It ends in a long ā, straight after the b: two people.", "كَتَبْنَا": "katab-nā: a new syllable, nā, straight after the b: we.",
    "سَأَلَهَا": "A short a before -hā: he asked her.", "سَأَلُوهَا": "A long ū before -hā: they asked her.",
    "سَأَلَهُمْ": "A short a before -hum: he asked them.", "سَأَلُوهُمْ": "A long ū before -hum: they asked them.",
    "زَارَنَا": "zā-ra-nā: long ā in the middle and a short a before -nā: he visited us.", "زَارُونَا": "zā-rū-nā: a long ū before -nā: they visited us.",
    "زُرْنَا": "zur-nā: a short u in the middle and no vowel before -nā: we visited.", "زُرْنَاهُمْ": "zur-nā-hum: we, then -hum: we visited them.",
    "سَمِعَنَا": "samiʿ-a-nā: a short a before -nā: he heard us.", "سَمِعُونَا": "samiʿ-ū-nā: a long ū before -nā: they heard us.",
    "سَمِعْنَا": "samiʿ-nā: no vowel before -nā: we heard.", "سَمِعْنَاهَا": "samiʿ-nā-hā: we, then -hā: we heard her.",
    "سَمِعَكُمْ": "A short a before -kum: he heard you (several).", "سَمِعُوكُمْ": "A long ū before -kum: they heard you (several).",
    "سَمِعْتُمْ": "It ends in -tum: you (several) do it.", "سَمِعْتُكُمْ": "-tu- and then -kum: I, then you (several).",
    "رَآهَا": "raʾ-ā-hā: a long ā before -hā: he saw her.", "رَأَوْهَا": "raʾ-aw-hā: aw before -hā: they saw her.",
    "رَأَيْنَاهَا": "raʾ-ay-nā-hā: we, then -hā: we saw her.", "رَأَتْهَا": "raʾ-at-hā: a t before -hā: she saw her.",
}
