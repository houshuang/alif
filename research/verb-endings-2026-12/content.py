"""Lesson and quiz content for the verb-endings page.

Markup: {d|…} marks the doer (prefix, ending or noun), {r|…} the receiver. The same string gives
the coloured text, the plain text and the voice input.
"""

TITLE = "Verb endings: who did it to whom, and how to say ـوا"

# ── Verb table ────────────────────────────────────────────────────────────
DOERS = ["I", "you (man)", "you (woman)", "he", "she", "we", "you (several)", "they"]
RECEIVERS = ["nobody", "me", "you", "him", "her", "us", "you (several)", "them"]
PRONOUN = {"me": "نِي", "you": "كَ", "him": "هُ", "her": "هَا", "us": "نَا", "you (several)": "كُمْ", "them": "هُمْ"}

# (form alone, form before an attached pronoun or None if the same)
VERBS = {
    "hear": {
        "label": "سَمِعَ", "past_en": "heard", "base_en": "hear", "s_en": "hears",
        "past": {
            "I": "سَمِعْ{d|تُ}", "you (man)": "سَمِعْ{d|تَ}", "you (woman)": "سَمِعْ{d|تِ}", "he": "سَمِعَ",
            "she": "سَمِعَ{d|تْ}", "we": "سَمِعْ{d|نَا}",
            "you (several)": ("سَمِعْ{d|تُمْ}", "سَمِعْ{d|تُمُو}"), "they": ("سَمِعُ{d|وا}", "سَمِعُ{d|و}"),
        },
        "present": {
            "I": "{d|أَ}سْمَعُ", "you (man)": "{d|تَ}سْمَعُ", "you (woman)": "{d|تَ}سْمَعِ{d|ينَ}", "he": "{d|يَ}سْمَعُ",
            "she": "{d|تَ}سْمَعُ", "we": "{d|نَ}سْمَعُ", "you (several)": "{d|تَ}سْمَعُ{d|ونَ}", "they": "{d|يَ}سْمَعُ{d|ونَ}",
        },
    },
    "visit": {
        "label": "زَارَ", "past_en": "visited", "base_en": "visit", "s_en": "visits",
        "past": {
            "I": "زُرْ{d|تُ}", "you (man)": "زُرْ{d|تَ}", "you (woman)": "زُرْ{d|تِ}", "he": "زَارَ",
            "she": "زَارَ{d|تْ}", "we": "زُرْ{d|نَا}",
            "you (several)": ("زُرْ{d|تُمْ}", "زُرْ{d|تُمُو}"), "they": ("زَارُ{d|وا}", "زَارُ{d|و}"),
        },
        "present": {
            "I": "{d|أَ}زُورُ", "you (man)": "{d|تَ}زُورُ", "you (woman)": "{d|تَ}زُورِ{d|ينَ}", "he": "{d|يَ}زُورُ",
            "she": "{d|تَ}زُورُ", "we": "{d|نَ}زُورُ", "you (several)": "{d|تَ}زُورُ{d|ونَ}", "they": "{d|يَ}زُورُ{d|ونَ}",
        },
    },
}
SAME_PERSON = {
    "I": {"me", "us"}, "we": {"me", "us"},
    "you (man)": {"you", "you (several)"}, "you (woman)": {"you", "you (several)"},
    "you (several)": {"you", "you (several)"},
}

# ── Tab 1 lesson ──────────────────────────────────────────────────────────
ENDINGS = [  # who, does it (past), does it (present), receives it
    ("I / me", "ـتُ", "أَ…", "ـنِي"),
    ("you (one)", "ـتَ / ـتِ", "تَـ… / تَـ…ـينَ", "ـكَ / ـكِ"),
    ("he / him", "—", "يَـ…", "ـهُ"),
    ("she / her", "ـتْ", "تَـ…", "ـهَا"),
    ("we / us", "ـنَا", "نَـ…", "ـنَا"),
    ("you (several)", "ـتُمْ", "تَـ…ـونَ", "ـكُمْ"),
    ("they / them", "ـوا", "يَـ…ـونَ", "ـهُمْ"),
    ("they / them, women", "ـنَ", "يَـ…ـنَ", "ـهُنَّ"),
]

NA_TESTS = [
    ("The verb starts with يـ or تـ → us. “We” in the present is نـ at the front.",
     [("{d|يَ}زُورُ{r|نَا}", "he visits us"), ("{d|نَ}زُورُ", "we visit")]),
    ("Another doer ending stands before it → us.",
     [("زَارَ{d|تْ}{r|نَا}", "she visited us"), ("زَارُ{d|و}{r|نَا}", "they visited us")]),
    ("Something is attached after it → we.",
     [("زُرْ{d|نَا}{r|هُمْ}", "we visited them")]),
    ("The middle of the verb is short or changed → we. The he-form is intact → us.",
     [("زُرْ{d|نَا}", "we visited"), ("زَارَ{r|نَا}", "he visited us"),
      ("رَأَيْ{d|نَا}", "we saw"), ("رَآ{r|نَا}", "he saw us")]),
    ("A regular verb looks the same without marks: سمعنا. Before “we” the letter has no vowel; before “us” it has a. "
     "In plain text the rest of the sentence decides.",
     [("سَمِعْ{d|نَا}", "we heard"), ("سَمِعَ{r|نَا}", "he heard us")]),
]

# Each side: (markup, English, what the learner chose in the grammar checks or None)
PAIRS = [
    [("زَارَ{r|نَا} {d|جَدِّي} فِي الصَّيْفِ.", "My grandfather visited us in the summer.", "We visited my grandfather"),
     ("زُرْ{d|نَا} {r|جَدِّي} فِي الصَّيْفِ.", "We visited my grandfather in the summer.", None)],
    [("زُرْ{d|نَا} {r|الْمُدِيرَ} أَمْسِ.", "We visited the director yesterday.", "The director visited us"),
     ("زَارَ{r|نَا} {d|الْمُدِيرُ} أَمْسِ.", "The director visited us yesterday.", None)],
    [("رَآ{r|نَا} فِي السُّوقِ.", "He saw us in the market.", "We saw him"),
     ("رَأَيْ{d|نَا}{r|هُ} فِي السُّوقِ.", "We saw him in the market.", None)],
    [("رَآ{r|نِي} {d|الْمُعَلِّمُ} فِي الشَّارِعِ.", "The teacher saw me in the street.", "The teacher saw us"),
     ("رَآ{r|نَا} {d|الْمُعَلِّمُ} فِي الشَّارِعِ.", "The teacher saw us in the street.", None)],
    [("الرَّجُلُ الَّذِي رَأَيْ{d|تُ}{r|هُ} أَمْسِ", "the man I saw yesterday", "the man who saw him"),
     ("{d|الرَّجُلُ الَّذِي} رَآ{r|هُ} أَمْسِ", "the man who saw him yesterday", None)],
    [("سَمِعْ{d|تُمْ} {r|كُلَّ شَيْءٍ}.", "You (several) heard everything.", "They heard everything"),
     ("سَمِعُ{d|وا} {r|كُلَّ شَيْءٍ}.", "They heard everything.", None)],
    [("سَ{d|أَ}زُورُ{r|كُمْ} غَدًا.", "I will visit you (several) tomorrow.", "We will visit you / I will visit them"),
     ("سَ{d|نَ}زُورُ{r|كُمْ} غَدًا.", "We will visit you (several) tomorrow.", None),
     ("سَ{d|أَ}زُورُ{r|هُمْ} غَدًا.", "I will visit them tomorrow.", None)],
    [("هَلْ {d|تَ}عْرِفِ{d|ينَ} {r|هَذَا الرَّجُلَ}؟", "Do you (a woman) know this man?", "Do they know / Does she know"),
     ("هَلْ {d|يَ}عْرِفُ{d|ونَ} {r|هَذَا الرَّجُلَ}؟", "Do they know this man?", None),
     ("هَلْ {d|تَ}عْرِفُ {r|هَذَا الرَّجُلَ}؟", "Does she (or: do you, a man) know this man?", None)],
]

# ـه on the verb (him), on the noun (his), or on both
HIM_HIS_PAIRS = [
    [("سَأَلَتْ{r|هُ} {d|أُمُّهُ} عَنِ الْمَدْرَسَةِ.", "His mother asked him about school.", "He asked his mother"),
     ("سَأَلَ {r|أُمَّهُ} عَنِ الْمَدْرَسَةِ.", "He asked his mother about school.", None),
     ("سَأَلَتْ{r|هُ} {d|الْأُمُّ} عَنِ الْمَدْرَسَةِ.", "The mother asked him about school.", None)],
    [("يُحِبُّ{r|هُ} {d|أَوْلَادُهُ}.", "His children love him.", "He loves his children"),
     ("{d|يُ}حِبُّ {r|أَوْلَادَهُ}.", "He loves his children.", None),
     ("يُحِبُّ{r|هُ} {d|الْأَوْلَادُ}.", "The children love him.", None)],
    [("تَرَكَ{r|هُمْ} {d|أَبُوهُمْ} فِي الْبَيْتِ.", "Their father left them at home.", "They left their father"),
     ("تَرَكُ{d|وا} {r|أَبَاهُمْ} فِي الْبَيْتِ.", "They left their father at home.", None)],
    [("سَاعَدَ{r|هَا} {d|أَخُوهَا}.", "Her brother helped her.", None),
     ("سَاعَدَ{d|تْ} {r|أَخَاهَا}.", "She helped her brother.", None)],
]

PREPOSITION_PAIRS = [
    [("قَالَ لَ{r|نَا} {d|أَبِي} الْحَقِيقَةَ.", "My father told us the truth.", None),
     ("قُلْ{d|نَا} لِ{r|أَبِي} الْحَقِيقَةَ.", "We told my father the truth.", None)],
    [("تَحَدَّثَ مَعَ{r|نَا} {d|الْأَبُ} عَنِ الْحَرْبِ.", "The father talked with us about the war.", None),
     ("تَحَدَّثْ{d|نَا} مَعَ {r|الْأَبِ} عَنِ الْحَرْبِ.", "We talked with the father about the war.", None)],
]

# ── Tab 1 quizzes ─────────────────────────────────────────────────────────
# (markup, tense, doer, receiver, English, the deciding mark if plain text is not enough: the quiz then shows full tashkeel, extra note)
FORMS = [
    ("زَارَ{r|نَا}", "past", "he", "us", "he visited us", None, "The he-form زار is intact, so ـنا is us."),
    ("زُرْ{d|نَا}", "past", "we", "nobody", "we visited", None, "The middle is short (زر, not زار), so ـنا is we."),
    ("زُرْ{d|نَا}{r|هُ}", "past", "we", "him", "we visited him", None, "Something follows ـنا, so ـنا is we."),
    ("زَارُ{d|و}{r|نَا}", "past", "they", "us", "they visited us", None, "ـو already says who did it, so ـنا is us."),
    ("زَارَ{d|تْ}{r|نَا}", "past", "she", "us", "she visited us", None, "ـت already says who did it, so ـنا is us."),
    ("زَارَ{d|تْ}{r|هُمْ}", "past", "she", "them", "she visited them", None, None),
    ("زَارُ{d|وا}", "past", "they", "nobody", "they visited", None, None),
    ("زَارَ{r|نِي}", "past", "he", "me", "he visited me", None, None),
    ("زَارَ{r|كُمْ}", "past", "he", "you (several)", "he visited you (several)", None, "ـكم receives. ـتم does."),
    ("زُرْ{d|تُمْ}", "past", "you (several)", "nobody", "you (several) visited", None, "ـتم does. ـكم receives."),
    ("زَارُ{d|و}{r|هَا}", "past", "they", "her", "they visited her", None, "ـها on a verb is her, never she."),
    ("سَمِعَ{r|هَا}", "past", "he", "her", "he heard her", None, "ـها on a verb is her, never she."),
    ("سَمِعَ{r|هُمْ}", "past", "he", "them", "he heard them", None, "ـهم on a verb is them, never they."),
    ("سَمِعُ{d|و}{r|هُ}", "past", "they", "him", "they heard him", None, "The silent alif of ـوا goes when something is attached."),
    ("سَمِعُ{d|و}{r|هُمْ}", "past", "they", "them", "they heard them", None, None),
    ("سَمِعْ{d|نَا}{r|كُمْ}", "past", "we", "you (several)", "we heard you (several)", None, "Something follows ـنا, so ـنا is we."),
    ("سَمِعَ{r|كُمْ}", "past", "he", "you (several)", "he heard you (several)", None, None),
    ("سَمِعُ{d|و}{r|كُمْ}", "past", "they", "you (several)", "they heard you (several)", None, None),
    ("سَمِعْ{d|تُمُو}{r|نَا}", "past", "you (several)", "us", "you (several) heard us", None, "ـتمو already says who did it, so ـنا is us."),
    ("سَمِعْ{d|تُ}{r|كُمْ}", "past", "I", "you (several)", "I heard you (several)", "سمعتُكم", None),
    ("زَارَ{d|تْ}{r|هُ}", "past", "she", "him", "she visited him", None, "With I or you the middle is short: زرته."),
    ("سَمِعْ{d|تُ}{r|هَا}", "past", "I", "her", "I heard her", "سمعتُها", None),
    ("سَمِعْ{d|نَا}", "past", "we", "nobody", "we heard", "سمعْنا", "The ع has no vowel (سمعْـ), so ـنا is we. With an a (سمعَـ) it would be he heard us. Without marks the two look the same, and only the sentence can tell you."),
    ("سَمِعَ{r|نَا}", "past", "he", "us", "he heard us", "سمعَنا", "The ع has an a (سمعَـ), so ـنا is us. With no vowel (سمعْـ) it would be we heard. Without marks the two look the same, and only the sentence can tell you."),
    ("رَآ{r|نَا}", "past", "he", "us", "he saw us", None, "رآ is the intact he-form. “We saw” is رأينا."),
    ("رَأَيْ{d|نَا}", "past", "we", "nobody", "we saw", None, "رأيـ is the changed form that comes before I, you and we."),
    ("رَآ{r|نِي}", "past", "he", "me", "he saw me", None, None),
    ("رَأَيْ{d|نَا}{r|هُمْ}", "past", "we", "them", "we saw them", None, "Something follows ـنا, so ـنا is we."),
    ("رَأَ{d|وْ}{r|نِي}", "past", "they", "me", "they saw me", None, None),
    ("رَأَ{d|تْ}{r|نَا}", "past", "she", "us", "she saw us", None, None),
    ("{d|يَ}زُورُ{r|نَا}", "present", "he", "us", "he visits us", None, "In the present “we” would be نـ at the front."),
    ("{d|نَ}زُورُ{r|كُمْ}", "present", "we", "you (several)", "we visit you (several)", None, None),
    ("{d|أَ}زُورُ{r|كُمْ}", "present", "I", "you (several)", "I visit you (several)", None, None),
    ("{d|أَ}زُورُ{r|هُمْ}", "present", "I", "them", "I visit them", None, None),
    ("{d|تَ}زُورِ{d|ينَ}", "present", "you", "nobody", "you (a woman) visit", None, "تـ…ـين is always one woman being spoken to."),
    ("{d|تَ}زُورُ{d|ونَ}{r|هُمْ}", "present", "you (several)", "them", "you (several) visit them", None, None),
    ("{d|يَ}زُورُ{d|ونَ}", "present", "they", "nobody", "they visit", None, None),
    ("{d|يَ}سْمَعُ{d|ونَ}{r|نَا}", "present", "they", "us", "they hear us", None, "Two ن in a row: ـون is they, ـنا is us."),
    ("{d|نَ}سْمَعُ{r|هُمْ}", "present", "we", "them", "we hear them", None, None),
    ("{d|يَ}سْمَعُ{r|هَا}", "present", "he", "her", "he hears her", None, None),
    ("{d|يُ}حِبُّ{r|نَا}", "present", "he", "us", "he loves us", None, None),
    ("{d|نُ}حِبُّ{r|هَا}", "present", "we", "her", "we love her", None, None),
    ("{d|يُ}حِبُّ{d|ونَ}{r|هُ}", "present", "they", "him", "they love him", None, None),
]

_FREE = "The noun after the verb takes the place that is still free."
# (markup, options with the correct one first, note, the deciding mark or None; as above)
SENTENCES = [
    ("زَارَ{r|نَا} {d|جَدِّي} فِي الصَّيْفِ.", ["My grandfather visited us.", "We visited my grandfather.", "My grandfather visited them.", "They visited my grandfather."],
     "ـنا receives (زار is intact), so جدي is the doer.", None),
    ("زُرْ{d|نَا} {r|الطَّبِيبَ} أَمْسِ.", ["We visited the doctor.", "The doctor visited us.", "The doctor visited me.", "They visited the doctor."],
     "زر is short, so ـنا is we. الطبيب receives.", None),
    ("سَأَلَتْ{r|هُ} {d|أُخْتُهُ} عَنِ الْكِتَابِ.", ["His sister asked him about the book.", "He asked his sister about the book.", "She asked his sister about the book.", "They asked his sister about the book."],
     "ـه receives, so أخته is the doer. The ـت agrees with her.", None),
    ("سَأَلَ {r|أُخْتَهُ} عَنِ الْكِتَابِ.", ["He asked his sister about the book.", "His sister asked him about the book.", "He asked her about his book.", "His sister asked them about the book."],
     "Nothing is attached to سأل. With his sister as the doer it would be سألت.", None),
    ("يُحِبُّ{r|هُ} {d|أَوْلَادُهُ}.", ["His children love him.", "He loves his children.", "They love his children.", "His child loves him."],
     "ـه receives, so أولاده is the doer. A verb before its doer stays singular.", None),
    ("تَرَكَ{r|هُمْ} {d|أَبُوهُمْ} فِي الْبَيْتِ.", ["Their father left them at home.", "They left their father at home.", "He left their father at home.", "Their father left him at home."],
     "ـهم on a verb is them. “They left” is تركوا.", None),
    ("سَاعَدَ{r|هُمُ} {d|الطُّلَّابُ}.", ["The students helped them.", "They helped the students.", "He helped the students.", "The students helped him."],
     "ـهم receives, so الطلاب is the doer. The verb stays singular before them.", None),
    ("سَاعَدُ{d|وا} {r|الطُّلَّابَ}.", ["They helped the students.", "The students helped them.", "The students helped us.", "You (several) helped the students."],
     "ـوا is they. The doer’s place is taken, so الطلاب receives.", None),
    ("سَمِعَ{r|كُمُ} {d|الْجِيرَانُ}.", ["The neighbours heard you (several).", "You (several) heard the neighbours.", "The neighbours heard them.", "They heard the neighbours."],
     "ـكم receives. ـتم would be the doer.", None),
    ("سَمِعْ{d|تُمُ} {r|الْجِيرَانَ}.", ["You (several) heard the neighbours.", "The neighbours heard you (several).", "They heard the neighbours.", "We heard the neighbours."],
     "ـتم does it. ـكم would receive.", None),
    ("يَعْرِفُ{r|هَا} {d|كُلُّ النَّاسِ}.", ["Everyone knows her.", "She knows everyone.", "He knows everyone.", "Everyone knows him."],
     "ـها is her, never she. “She knows” starts with تـ.", None),
    ("{d|تَ}عْرِفُ {r|كُلَّ النَّاسِ}.", ["She knows everyone.", "Everyone knows her.", "They know everyone.", "Everyone knows him."],
     "تـ at the front is she (or you). Nothing is attached at the end.", None),
    ("سَأَلَتْ{r|نَا} {d|الْمُعَلِّمَةُ}.", ["The teacher asked us.", "We asked the teacher.", "The teacher asked them.", "She asked the teacher."],
     "ـت already stands for a woman doing it, so ـنا is us.", None),
    ("سَأَلْ{d|نَا} {r|الْمُعَلِّمَةَ}.", ["We asked the teacher.", "The teacher asked us.", "They asked the teacher.", "The teacher asked me."],
     "The ل has no vowel, so ـنا is we. Without marks you can still tell: if the teacher had asked, it would be سألتنا.", "سألْنا المعلمة."),
    ("قَالَ لَ{r|نَا} {d|أَبِي} الْحَقِيقَةَ.", ["My father told us the truth.", "We told my father the truth.", "He told my father the truth.", "My father told them the truth."],
     "ـنا hangs on لـ, so it is us. أبي is the doer.", None),
    ("قُلْ{d|نَا} لِ{r|أَبِي} الْحَقِيقَةَ.", ["We told my father the truth.", "My father told us the truth.", "They told my father the truth.", "My father told me the truth."],
     "قل is short (not قال), so ـنا is we. لأبي is to my father.", None),
    ("تَحَدَّثَ مَعَ{r|نَا} {d|الْأَبُ}.", ["The father talked with us.", "We talked with the father.", "The father talked with them.", "They talked with the father."],
     "ـنا hangs on مع, so it is us.", None),
    ("تَحَدَّثْ{d|نَا} مَعَ {r|الْأَبِ}.", ["We talked with the father.", "The father talked with us.", "They talked with the father.", "The father talked with me."],
     "ـنا is on the verb, and the other person comes after مع.", None),
    ("{d|الرَّجُلُ الَّذِي} زَارَ{r|نِي} أَمْسِ", ["the man who visited me", "the man I visited", "the man who visited us", "the man they visited"],
     "ـني is always me, always receiving.", None),
    ("الرَّجُلُ الَّذِي زُرْ{d|تُ}{r|هُ} أَمْسِ", ["the man I visited", "the man who visited me", "the man who visited him", "the man he visited"],
     "ـتُ is I. ـه points back to the man.", "الرجل الذي زرتُه أمس"),
    ("رَآ{r|نَا} {d|الْأَوْلَادُ} فِي السُّوقِ.", ["The boys saw us in the market.", "We saw the boys in the market.", "The boy saw us in the market.", "The boys saw him in the market."],
     "رآ is the he-form, so ـنا is us. The verb stays singular before a plural doer.", None),
    ("رَأَيْ{d|نَا} {r|الْأَوْلَادَ} فِي السُّوقِ.", ["We saw the boys in the market.", "The boys saw us in the market.", "They saw the boys in the market.", "We saw the boy in the market."],
     "رأيـ is the form that comes before I, you and we.", None),
    ("سَ{d|نَ}زُورُ{r|هُمْ} غَدًا.", ["We will visit them tomorrow.", "They will visit us tomorrow.", "I will visit them tomorrow.", "We will visit you (several) tomorrow."],
     "نـ is we, ـهم is them.", None),
    ("سَ{d|يَ}زُورُ{d|ونَ}{r|نَا} غَدًا.", ["They will visit us tomorrow.", "We will visit them tomorrow.", "He will visit us tomorrow.", "You (several) will visit us tomorrow."],
     "يـ…ـون is they, ـنا after it is us.", None),
]

HIM_HIS = [
    ("تَرَكَ{r|هُ} {d|أَبُوهُ} فِي الْبَيْتِ.", ["His father left him at home.", "He left his father at home.", "The father left him at home.", "His father left her at home."],
     "ـه on the verb is him, so the father is the doer. أبوه is also the doer’s form.", None),
    ("تَرَكَ {r|أَبَاهُ} فِي الْبَيْتِ.", ["He left his father at home.", "His father left him at home.", "He left him at home.", "His father left them at home."],
     "Nothing is attached to the verb, and أباه is the receiver’s form.", None),
    ("سَاعَدَ{r|هُ} {d|أَخُوهُ}.", ["His brother helped him.", "He helped his brother.", "The brother helped him.", "He helped her brother."],
     "ـه on the verb is him. ـه on أخو only says whose brother.", None),
    ("سَاعَدَ {r|أَخَاهُ}.", ["He helped his brother.", "His brother helped him.", "His brother helped us.", "He helped him."],
     "Nothing is attached to the verb, and أخاه is the receiver’s form.", None),
    ("سَاعَدَ{r|هُ} {d|الطَّبِيبُ}.", ["The doctor helped him.", "He helped the doctor.", "His doctor helped him.", "He helped his doctor."],
     "ـه on the verb is him. The doctor has no owner here.", None),
    ("زَارَتْ{r|هُ} {d|أُخْتُهُ} أَمْسِ.", ["His sister visited him.", "He visited his sister.", "The sister visited him.", "She visited his sister."],
     "ـه on the verb is him, and ـت agrees with the sister.", None),
    ("زَارَ {r|أُخْتَهُ} أَمْسِ.", ["He visited his sister.", "His sister visited him.", "He visited her.", "His sister visited them."],
     "Nothing is attached to زار. If the sister did it, the verb would have ـت.", None),
    ("يُحِبُّ{r|هُ} {d|أَصْدِقَاؤُهُ}.", ["His friends love him.", "He loves his friends.", "The friends love him.", "His friend loves him."],
     "ـه on the verb is him. The hamza on و shows the u of the doer.", None),
    ("{d|يُ}حِبُّ {r|أَصْدِقَاءَهُ}.", ["He loves his friends.", "His friends love him.", "They love his friends.", "He loves his friend."],
     "Nothing is attached at the end of the verb, so the friends receive.", None),
    ("يَعْرِفُ{r|هُ} {d|جِيرَانُهُ}.", ["His neighbours know him.", "He knows his neighbours.", "The neighbours know him.", "His neighbours know her."],
     "ـه on the verb is him, so the neighbours are the doers.", None),
    ("{d|يَ}عْرِفُ {r|جِيرَانَهُ}.", ["He knows his neighbours.", "His neighbours know him.", "He knows him.", "They know his neighbours."],
     "The only ـه is on the noun: his.", None),
    ("سَمِعَ{r|هَا} {d|أَبُوهَا}.", ["Her father heard her.", "She heard her father.", "Her father heard him.", "He heard her father."],
     "ـها on the verb is her, and أبوها is the doer’s form.", None),
    ("سَمِعَ{d|تْ} {r|أَبَاهَا}.", ["She heard her father.", "Her father heard her.", "He heard her father.", "She heard her."],
     "ـت is the doer, she. أباها is the receiver’s form.", None),
    ("رَآ{r|هُمْ} {d|أَبُوهُمْ} فِي السُّوقِ.", ["Their father saw them in the market.", "They saw their father in the market.", "Their father saw him in the market.", "He saw their father in the market."],
     "ـهم on the verb is them. “They saw” is رأوا.", None),
    ("رَأَ{d|وْا} {r|أَبَاهُمْ} فِي السُّوقِ.", ["They saw their father in the market.", "Their father saw them in the market.", "He saw their father in the market.", "They saw them in the market."],
     "ـوا is they, and أباهم is the receiver’s form.", None),
    ("سَأَلَ{r|هَا} {d|أَخُوهُ}.", ["His brother asked her.", "Her brother asked him.", "She asked his brother.", "He asked her brother."],
     "Two different people: ـها on the verb is her, ـه on the noun is his.", None),
    ("زَارَ{r|نَا} {d|أَبُوهُ}.", ["His father visited us.", "We visited his father.", "Our father visited him.", "He visited our father."],
     "زار is intact, so ـنا is us. أبوه is the doer’s form.", None),
    ("زُرْ{d|نَا} {r|أَبَاهُ}.", ["We visited his father.", "His father visited us.", "We visited him.", "Our father visited him."],
     "زر is short, so ـنا is we. أباه is the receiver’s form.", None),
]

# ── Tab 2: ـوا ─────────────────────────────────────────────────────────────
# (vowelled, said, English, wrong reading to avoid or None)
WAW_RULES = [
    ("The و only makes the u before it long. There is no w and no extra vowel. The alif is a spelling sign and has no sound.",
     [("كَانُوا", "kānū", "they were", "kānuwā"), ("قَالُوا", "qālū", "they said", "qāluwā"), ("ذَهَبُوا", "dhahabū", "they went", "dhahabuwā")]),
    ("ـون: the same long ū, then -na. At a pause only -ūn is heard.",
     [("يَذْهَبُونَ", "yadhhabūn(a)", "they go", "yadhhabuwna"), ("تَعْرِفُونَ", "taʿrifūn(a)", "you (several) know", None)]),
    ("With a pronoun attached the alif disappears. The ū stays, and by ear it is all that separates “they” from “he”.",
     [("سَأَلُوهُ", "saʾalūh(u)", "they asked him", "saʾaluwahu"), ("سَأَلَهُ", "saʾalah(u)", "he asked him", None)]),
    ("Before الـ the ū becomes short and runs straight into the next word.",
     [("كَتَبُوا الدَّرْسَ", "katabu d-dars", "they wrote the lesson", "katabū ad-dars"), ("قَالُوا الْحَقَّ", "qālu l-ḥaqq", "they told the truth", None)]),
]
W_RULES = [
    ("After an a, the و closes the syllable: aw. This happens in plurals of verbs whose he-form ends in the sound ā (رأى, مشى, اشترى). The alif is still silent.",
     [("رَأَوْا", "raʾaw", "they saw", "raʾawā"), ("مَشَوْا", "mashaw", "they walked", "mashawā"), ("اِشْتَرَوْا", "ishtaraw", "they bought", None), ("يَنْسَوْنَ", "yansawn(a)", "they forget", None)]),
    ("With its own vowel, the و is an ordinary w.",
     [("هُوَ", "huwa", "he", None), ("وَلَدٌ", "walad", "a boy", None)]),
]
WAW_SETS = [
    [("كَتَبَ", "katab(a)", "he wrote"), ("كَتَبُوا", "katabū", "they wrote"), ("كَتَبَا", "katabā", "the two of them wrote")],
    [("نَسُوا", "nasū", "they forgot (he-form نَسِيَ)"), ("مَشَوْا", "mashaw", "they walked (he-form مَشَى)")],
    [("سَأَلَهَا", "saʾalahā", "he asked her"), ("سَأَلُوهَا", "saʾalūhā", "they asked her")],
    [("زَارَنَا", "zāranā", "he visited us"), ("زَارُونَا", "zārūnā", "they visited us"), ("زُرْنَا", "zurnā", "we visited")],
    [("يَدْعُو", "yadʿū", "he calls (one person: no alif)"), ("دَعَوْا", "daʿaw", "they called")],
]

# (vowelled, English, options with the correct one first, note)
SAY = [
    ("كَانُوا", "they were", ["kānū", "kānuwā", "kānaw", "kānuwa"], "u + و = ū. The alif is silent."),
    ("قَالُوا", "they said", ["qālū", "qāluwā", "qālaw", "qālā"], "u + و = ū. The alif is silent."),
    ("ذَهَبُوا", "they went", ["dhahabū", "dhahabuwā", "dhahabā", "dhahabaw"], "u + و = ū. The alif is silent."),
    ("لَمْ يَكْتُبُوا", "they did not write", ["lam yaktubū", "lam yaktubuwā", "lam yaktubūn", "lam yaktubaw"], "After لم the ن goes and a silent alif is written. The sound is ū."),
    ("يَعْرِفُونَ", "they know", ["yaʿrifūn(a)", "yaʿrifuwn(a)", "yaʿrifawn(a)", "yaʿrifuwan"], "The و only makes the u long."),
    ("سَأَلُوهُ", "they asked him", ["saʾalūh(u)", "saʾaluwah(u)", "saʾalah(u)", "saʾalawh(u)"], "The alif is gone, the long ū stays."),
    ("زَارُونَا", "they visited us", ["zārūnā", "zāruwanā", "zāranā", "zārawnā"], "zāranā would be “he visited us”."),
    ("كَتَبُوا الدَّرْسَ", "they wrote the lesson", ["katabu d-dars", "katabuwa d-dars", "katabū ad-dars", "kataba d-dars"], "Before الـ the ū is short."),
    ("رَأَوْا", "they saw", ["raʾaw", "raʾū", "raʾawā", "raʾuwā"], "He-form رأى ends in ā, so the plural ends in aw. The alif is silent."),
    ("مَشَوْا", "they walked", ["mashaw", "mashū", "mashawā", "mashuwā"], "He-form مشى ends in ā, so the plural ends in aw."),
    ("اِشْتَرَوْا", "they bought", ["ishtaraw", "ishtarawā", "ishtaruwā", "ishtarā"], "He-form اشترى ends in ā, so the plural ends in aw."),
    ("نَسُوا", "they forgot", ["nasū", "nasaw", "nasuwā", "nasawā"], "He-form نَسِيَ ends in -iya, not ā, so the plural has the ordinary ū."),
    ("يَنْسَوْنَ", "they forget", ["yansawn(a)", "yansūn(a)", "yansuwn(a)", "yansawān"], "Present ينسى ends in ā, so aw + na."),
    ("يَبْنُونَ", "they build", ["yabnūn(a)", "yabnawn(a)", "yabnuwn(a)", "yabnuwan"], "Present يبني ends in ī, so the ordinary ū."),
    ("يَدْعُو", "he calls", ["yadʿū", "yadʿuwa", "yadʿaw", "yadʿuwā"], "One person: the و belongs to the verb, and it is still just ū."),
    ("هُوَ", "he", ["huwa", "hū", "huw", "hawa"], "Here the و has its own vowel, so it is a real w."),
]

# groups of forms that differ only in the ending; every member is asked by ear
HEAR = [
    [("كَتَبَ", "he wrote"), ("كَتَبُوا", "they wrote"), ("كَتَبَا", "the two of them wrote"), ("كَتَبْنَا", "we wrote")],
    [("سَأَلَهَا", "he asked her"), ("سَأَلُوهَا", "they asked her"), ("سَأَلَهُمْ", "he asked them"), ("سَأَلُوهُمْ", "they asked them")],
    [("زَارَنَا", "he visited us"), ("زَارُونَا", "they visited us"), ("زُرْنَا", "we visited"), ("زُرْنَاهُمْ", "we visited them")],
    [("سَمِعَنَا", "he heard us"), ("سَمِعُونَا", "they heard us"), ("سَمِعْنَا", "we heard"), ("سَمِعْنَاهَا", "we heard her")],
    [("سَمِعَكُمْ", "he heard you (several)"), ("سَمِعُوكُمْ", "they heard you (several)"), ("سَمِعْتُمْ", "you (several) heard"), ("سَمِعْتُكُمْ", "I heard you (several)")],
    [("رَآهَا", "he saw her"), ("رَأَوْهَا", "they saw her"), ("رَأَيْنَاهَا", "we saw her"), ("رَأَتْهَا", "she saw her")],
]
