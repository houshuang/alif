"""Content of the listening phonology page: rules with audio examples.

An example is (arabic, heard, english) or (arabic, heard, english, opts): opts "voice" overrides the
text sent to the voice (build.voice_text), "spoken" adds a no-endings clip (voice text, heard).
`heard` transliterates how the phrase is spoken: syllables joined by "·", al- and assimilated
articles joined by "-", the last word in pausal form (the audio is generated that way, see
build.py). Revised 2026-12-04 after reviews by Claude Fable and gemini-4-neon (README).
"""

TITLE = "How Arabic words join when spoken"

SECTIONS = [
    {
        "id": "boundaries",
        "title": "Where a word starts, and the pause",
        "rules": [
            {
                "rule": "Every Arabic word begins with a consonant (ء counts). So a vowel just before a word's "
                        "first consonant belongs to the previous word, and syllables run across word boundaries: "
                        "listen for the consonant that opens each word. In fast speech ء itself weakens "
                        "(min ʾayna → mi·nay·na).",
                "examples": [
                    ("كَتَبَ الْوَلَدُ الدَّرْسَ.", "ka·ta·bal-wa·la·dud-dars", "The boy wrote the lesson."),
                    ("ذَهَبَتْ أُخْتِي إِلَى الْمَدْرَسَةِ.", "dha·ha·bat ʾukh·tī ʾi·lal-mad·ra·sa(h)", "My sister went to school."),
                ],
            },
            {
                "rule": "Before a pause (end of a sentence, a comma, a breath) the final short vowel and -un / -in "
                        "drop: kitābun → kitāb. ة becomes -a(h): risālatun, risālatan → risāla(h). -hu / -hi "
                        "become -h. -an becomes a long -ā in careful speech; many speakers, and this voice, keep "
                        "-an. Every transliteration on this page shows the last word this way.",
                "examples": [
                    ("عِنْدِي كِتَابٌ.", "ʿin·dī ki·tāb", "I have a book."),
                    ("هَذِهِ رِسَالَةٌ.", "hā·dhi·hī ri·sā·la(h)", "This is a letter."),
                    ("اشْتَرَيْتُ كِتَابًا.", "ʾish·ta·ray·tu ki·tā·ban", "I bought a book. (careful: ki·tā·bā)"),
                ],
            },
        ],
    },
    {
        "id": "wasl",
        "title": "The alif that disappears (hamzat al-waṣl)",
        "rules": [
            {
                "rule": "The alif of al- is only pronounced at the start of an utterance. After a vowel it "
                        "disappears and the vowel runs straight into the l. A long vowel before it becomes short, "
                        "in particles and verbs alike: fī → fi, ilā → ila, hādhā → hādha, qālū → qālu.",
                "examples": [
                    ("الْبَيْتُ كَبِيرٌ.", "ʾal-bay·tu ka·bīr", "The house is big. (start: the alif is heard)"),
                    ("أَنَا فِي الْبَيْتِ.", "ʾa·nā fil-bayt", "I am in the house."),
                    ("هَذَا الْكِتَابُ جَدِيدٌ.", "hā·dhal-ki·tā·bu ja·dīd", "This book is new."),
                    ("قَالُوا الْحَقَّ.", "qā·lul-ḥaqq", "They told the truth."),
                ],
            },
            {
                "rule": "The same alif starts the past tense, imperative and verbal noun of forms VII–X, the "
                        "imperative of form I (اُكْتُبْ، اِذْهَبْ), and ابْن، اسْم، امْرَأَة، اثْنَان. Inside a sentence "
                        "it drops, and the word's first consonant closes the previous syllable.",
                "examples": [
                    ("ثُمَّ انْتَظَرْنَا قَلِيلًا.", "thum·man·ta·ẓar·nā qa·lī·lan", "Then we waited a little."),
                    ("وَاسْتَمَعَ إِلَى الْأَخْبَارِ.", "was·ta·ma·ʿa ʾi·lal-ʾakh·bār", "And he listened to the news."),
                    ("قَالَ اذْهَبْ إِلَى الْبَيْتِ.", "qā·ladh·hab ʾi·lal-bayt", "He said: go home.", {"voice": "قَالَ ذْهَبْ إِلَى الْبَيْتْ."}),
                    ("وَاسْمُهُ أَحْمَدُ.", "was·mu·hū ʾaḥ·mad", "And his name is Ahmad."),
                ],
            },
            {
                "rule": "If the previous word ends in a consonant, a short helping vowel joins them: usually i "
                        "(including after tanwīn: -un, -an, -in + al- → -u·ni-, -a·ni-, -i·ni-), a after مِنْ "
                        "before al-, and u after -hum / -kum / -tum.",
                "examples": [
                    ("خَرَجَ مِنَ الْبَيْتِ.", "kha·ra·ja mi·nal-bayt", "He went out of the house. (min → mina)"),
                    ("سَأَلَ عَنِ الطَّرِيقِ.", "sa·ʾa·la ʿa·niṭ-ṭa·rīq", "He asked about the way. (ʿan → ʿani)", {"voice": "سَأَلَ عَنِ طَّرِيقْ."}),
                    ("قَالَتِ الْبِنْتُ نَعَمْ.", "qā·la·til-bin·tu na·ʿam", "The girl said yes. (qālat → qālati)"),
                    ("قَرَأْتُ كِتَابًا الْيَوْمَ.", "qa·raʾ·tu ki·tā·ba·nil-yawm", "I read a book today. (kitāban → kitābani)"),
                    ("وَعَلَيْكُمُ السَّلَامُ.", "wa·ʿa·lay·ku·mus-sa·lām", "And upon you be peace. (kum → kumu)"),
                ],
            },
        ],
    },
    {
        "id": "sun",
        "title": "Sun letters: al- blends into the next consonant",
        "rules": [
            {
                "rule": "Before t th d dh r z s sh ṣ ḍ ṭ ẓ l n, the l of al- is not said: the next consonant is "
                        "doubled instead, so al-nās is an-nās. Before the other (moon) letters the l is heard.",
                "examples": [
                    ("النَّاسُ هُنَا.", "ʾan-nā·su hu·nā", "The people are here."),
                    ("الشَّمْسُ حَارَّةٌ.", "ʾash-sham·su ḥār·ra(h)", "The sun is hot."),
                    ("الرَّجُلُ يَقْرَأُ.", "ʾar-ra·ju·lu yaq·raʾ", "The man is reading."),
                    ("الْقَمَرُ جَمِيلٌ.", "ʾal-qa·ma·ru ja·mīl", "The moon is beautiful. (moon letter: l heard)"),
                ],
            },
            {
                "rule": "Together with the disappearing alif, a whole al- can shrink to a doubled consonant "
                        "glued to the previous vowel.",
                "examples": [
                    ("اشْتَرَيْتُ خُبْزًا مِنَ السُّوقِ.", "ʾish·ta·ray·tu khub·zan mi·nas-sūq", "I bought bread at the market."),
                    ("ذَهَبَ إِلَى النَّهْرِ.", "dha·ha·ba ʾi·lan-nahr", "He went to the river."),
                ],
            },
        ],
    },
    {
        "id": "prefixes",
        "title": "One-letter prefixes",
        "rules": [
            {
                "rule": "وَ، فَ، بِ، لِ، كَ، سَ are written joined to the next word and heard as its first syllable. "
                        "With al- they give wal-, fal-, bil-, kal-, lil- (with a sun letter: was-, bis-, lin- …); "
                        "before a waṣl word they swallow its alif (wa + istamaʿa → was·ta·ma·ʿa).",
                "examples": [
                    ("وَالْبَيْتُ قَرِيبٌ.", "wal-bay·tu qa·rīb", "And the house is near."),
                    ("ذَهَبَ بِالسَّيَّارَةِ.", "dha·ha·ba bis-say·yā·ra(h)", "He went by car."),
                    ("هَذَا لِلنَّاسِ.", "hā·dhā lin-nās", "This is for the people."),
                    ("هُوَ كَالْأَسَدِ.", "hu·wa kal-ʾa·sad", "He is like a lion."),
                    ("سَأَكْتُبُ لَهُ غَدًا.", "sa·ʾak·tu·bu la·hū gha·dan", "I will write to him tomorrow."),
                ],
            },
        ],
    },
    {
        "id": "linking",
        "title": "ة and n",
        "rules": [
            {
                "rule": "ة is heard as -at- whenever something follows it in the same phrase: an ending, a "
                        "suffix, or the second noun of X of Y. Even in spontaneous speech, where case vowels go, "
                        "the t stays in X of Y and before suffixes (madīnat al-quds, madīnatī).",
                "examples": [
                    ("هَذِهِ مَدِينَةٌ كَبِيرَةٌ.", "hā·dhi·hī ma·dī·na·tun ka·bī·ra(h)", "This is a big city."),
                    ("مَدِينَةُ الْقُدْسِ قَدِيمَةٌ.", "ma·dī·na·tul-qud·si qa·dī·ma(h)", "The city of Jerusalem is old."),
                    ("مَدِينَتِي جَمِيلَةٌ.", "ma·dī·na·tī ja·mī·la(h)", "My city is beautiful."),
                ],
            },
            {
                "rule": "n before b sounds like m in all fluent speech: مِنْ بَعْدِ → mim baʿd.",
                "examples": [],
            },
        ],
    },
    {
        "id": "endings",
        "title": "Endings worth predicting",
        "rules": [
            {
                "rule": "After a preposition, and as the second noun of X of Y, a noun ends in -i (indefinite -in).",
                "examples": [
                    ("جَلَسَ فِي غُرْفَةٍ صَغِيرَةٍ.", "ja·la·sa fī ghur·fa·tin ṣa·ghī·ra(h)", "He sat in a small room."),
                    ("ذَهَبْتُ مَعَ صَدِيقٍ قَدِيمٍ.", "dha·hab·tu ma·ʿa ṣa·dī·qin qa·dīm", "I went with an old friend."),
                ],
            },
            {
                "rule": "X of Y (iḍāfa): the first noun has no al- and no -n; the second ends in -i. "
                        "bābu l-bayti = the door of the house.",
                "examples": [
                    ("بَابُ الْبَيْتِ مَفْتُوحٌ.", "bā·bul-bay·ti maf·tūḥ", "The door of the house is open."),
                    ("قَرَأْتُ كِتَابَ الْأُسْتَاذِ الْيَوْمَ.", "qa·raʾ·tu ki·tā·bal-ʾus·tā·dhil-yawm", "I read the teacher's book today."),
                ],
            },
            {
                "rule": "Subject -u, object -a. Arabic often puts the verb first, so the endings tell you who "
                        "did what when the order is unusual.",
                "examples": [
                    ("قَرَأَ الطَّالِبُ الرِّسَالَةَ.", "qa·ra·ʾaṭ-ṭā·li·bur-ri·sā·la(h)", "The student read the letter."),
                    ("قَرَأَ الرِّسَالَةَ الطَّالِبُ.", "qa·ra·ʾar-ri·sā·la·taṭ-ṭā·lib", "The student read the letter (object first).", {"voice": "قَرَأَ الرِّسَالَةَ طَّالِبْ."}),
                ],
            },
            {
                "rule": "Indefinite nouns add -n: -un, -an, -in. -an is usually written with an alif (not after "
                        "ة or ـاء: رِسَالَةً، مَسَاءً). Spontaneous speech keeps -an on adverbs and set phrases "
                        "(shukran, jiddan, ṭabʿan, ʾayḍan) but usually drops it on ordinary objects.",
                "examples": [
                    ("شُكْرًا جَزِيلًا.", "shuk·ran ja·zī·lan", "Thank you very much."),
                    ("أَنَا الْيَوْمَ مَشْغُولٌ جِدًّا.", "ʾa·nal-yaw·ma mash·ghū·lun jid·dan", "I am very busy today."),
                ],
            },
            {
                "rule": "An adjective copies its noun's ending and definiteness, so the same ending is heard "
                        "twice in a row.",
                "examples": [
                    ("الْبَيْتُ الْكَبِيرُ قَدِيمٌ.", "ʾal-bay·tul-ka·bī·ru qa·dīm", "The big house is old."),
                    ("سَكَنَ فِي بَيْتٍ كَبِيرٍ جِدًّا.", "sa·ka·na fī bay·tin ka·bī·rin jid·dan", "He lived in a very big house."),
                ],
            },
            {
                "rule": "After إِنَّ / أَنَّ the subject takes -a; after كَانَ the predicate takes -a. So -a on "
                        "a subject-like noun often means one of these came before.",
                "examples": [
                    ("إِنَّ الْجَوَّ جَمِيلٌ.", "ʾin·nal-jaw·wa ja·mīl", "The weather is indeed nice."),
                    ("كَانَ الْجَوُّ جَمِيلًا.", "kā·nal-jaw·wu ja·mī·lan", "The weather was nice."),
                ],
            },
            {
                "rule": "Present verbs end in -u; after أَنْ / لَنْ in -a; after لَمْ the vowel goes. Plural -ūna "
                        "loses its -na after these particles.",
                "examples": [
                    ("هُوَ يَكْتُبُ رِسَالَةً.", "hu·wa yak·tu·bu ri·sā·la(h)", "He is writing a letter."),
                    ("لَنْ يَكْتُبَ الْيَوْمَ.", "lan yak·tu·bal-yawm", "He will not write today."),
                    ("لَمْ يَكْتُبْ شَيْئًا.", "lam yak·tub shay·ʾan", "He wrote nothing."),
                    ("هُمْ لَمْ يَكْتُبُوا.", "hum lam yak·tu·bū", "They did not write."),
                ],
            },
            {
                "rule": "Sound masculine plurals end in -ūna as subject, -īna otherwise; at a pause and in "
                        "spontaneous speech -ūn / -īn, often -īn for everything. Duals: -āni / -ayni (-ān / -ayn). "
                        "Feminine plurals end in -āt. These long endings survive in speech: good anchors.",
                "examples": [
                    ("الْمُعَلِّمُونَ هُنَا.", "ʾal-mu·ʿal·li·mū·na hu·nā", "The teachers are here."),
                    ("تَكَلَّمْتُ مَعَ الْمُعَلِّمِينَ.", "ta·kal·lam·tu ma·ʿal-mu·ʿal·li·mīn", "I spoke with the teachers."),
                    ("عِنْدِي كِتَابَانِ جَدِيدَانِ.", "ʿin·dī ki·tā·bā·ni ja·dī·dān", "I have two new books."),
                ],
            },
            {
                "rule": "A pronoun suffix sits after the case vowel: kitābu-hu, kitāba-hu, kitābi-hi. -hu becomes "
                        "-hi after i, ī or ay (fīhi, ʿalayhi), and -hum becomes -him the same way. -ī “my” replaces "
                        "the case vowel, so kitābī shows no case.",
                "examples": [
                    ("كِتَابُهُ جَدِيدٌ.", "ki·tā·bu·hū ja·dīd", "His book is new."),
                    ("قَرَأْتُ كِتَابَهُ أَمْسِ.", "qa·raʾ·tu ki·tā·ba·hū ʾams", "I read his book yesterday."),
                    ("نَظَرْتُ فِي كِتَابِهِ الْجَدِيدِ.", "na·ẓar·tu fī ki·tā·bi·hil-ja·dīd", "I looked in his new book."),
                    ("ذَهَبْتُ إِلَيْهِمْ.", "dha·hab·tu ʾi·lay·him", "I went to them."),
                ],
            },
        ],
    },
    {
        "id": "speech",
        "title": "What survives in spontaneous speech",
        "rules": [
            {
                "rule": "In interviews, talk shows and podcasts most case vowels are dropped, as if every word "
                        "stood before a pause. What stays: -an on adverbs and set phrases; the consonants of verb "
                        "person endings (-t, -nā, -tum), though the short vowel of -tu / -ta / -ti often goes "
                        "(dhahabt); plural and dual endings as -ūn / -īn / -ān; pronoun suffixes; ة as -at in X of "
                        "Y; the al- blends, and helping vowels before al-. News bulletins and audiobooks keep most "
                        "endings inside a phrase. Easy Listening alternates: cards marked “no endings” are played "
                        "the spontaneous way.",
                "examples": [
                    ("ذَهَبْتُ إِلَى السُّوقِ وَاشْتَرَيْتُ خُبْزًا.",
                     "dha·hab·tu ʾi·las-sū·qi wash·ta·ray·tu khub·zan",
                     "I went to the market and bought bread.",
                     {"spoken": ("ذَهَبْتْ إِلَسُّوقْ وَاشْتَرَيْتْ خُبْزْ.", "dha·habt ʾi·las-sūq wash·ta·rayt khubz")}),
                ],
            },
        ],
    },
    {
        "id": "pairs",
        "title": "Hear the difference: contrasting pairs",
        "rules": [
            {
                "rule": "al- before a sun letter is heard only as a doubled consonant, so “the” versus “a” comes down to how long one consonant is held. In كَتَبَ الْوَلَدُ الدَّرْسَ nothing like “ul” comes before dars: listen for wa·la·dud-dars, a held d. The grammar does not force “the” here (the boy could write دَرْسًا, a lesson), so the doubling is the real cue.",
                "examples": [],
                "pairs": [
                    [
                        ("كَتَبَ الْوَلَدُ دَرْسًا طَوِيلًا.", "ka·ta·bal-wa·la·du dar·san ṭa·wī·lan", "The boy wrote a long lesson.", {"for_voice": True}),
                        ("كَتَبَ الْوَلَدُ الدَّرْسَ الطَّوِيلَ.", "ka·ta·bal-wa·la·dud-dar·saṭ-ṭa·wīl", "The boy wrote the long lesson. (the: dd, ṭṭ)", {"for_voice": True}),
                    ],
                    [
                        ("هَذَا كِتَابُ طَالِبٍ.", "hā·dhā ki·tā·bu ṭā·lib", "This is a student's book.", {"for_voice": True}),
                        ("هَذَا كِتَابُ الطَّالِبِ.", "hā·dhā ki·tā·buṭ-ṭā·lib", "This is the student's book. (only cue: ṭṭ)", {"for_voice": True}),
                    ],
                    [
                        ("هَذَا كِتَابُ مُعَلِّمٍ.", "hā·dhā ki·tā·bu mu·ʿal·lim", "This is a teacher's book.", {"for_voice": True}),
                        ("هَذَا كِتَابُ الْمُعَلِّمِ.", "hā·dhā ki·tā·bul-mu·ʿal·lim", "This is the teacher's book. (moon letter: l heard)", {"for_voice": True}),
                    ],
                ],
            },
            {
                "rule": "al- on the adjective is what separates a phrase (“the handsome man”) from a sentence (“the man is handsome”). Before a sun letter the whole difference is again one doubled consonant. When an English sentence would be ambiguous, Arabic adds هُوَ / هِيَ between the two halves.",
                "examples": [],
                "pairs": [
                    [
                        ("الرَّجُلُ الْوَسِيمُ", "ʾar-ra·ju·lul-wa·sīm", "the handsome man (a phrase)", {"for_voice": True}),
                        ("الرَّجُلُ وَسِيمٌ.", "ʾar-ra·ju·lu wa·sīm", "The man is handsome. (a sentence)", {"for_voice": True}),
                    ],
                    [
                        ("الْبِنْتُ الصَّغِيرَةُ", "ʾal-bin·tuṣ-ṣa·ghī·ra(h)", "the little girl", {"for_voice": True}),
                        ("الْبِنْتُ صَغِيرَةٌ.", "ʾal-bin·tu ṣa·ghī·ra(h)", "The girl is little. (only cue: ṣṣ vs ṣ)", {"for_voice": True}),
                    ],
                    [
                        ("بَيْتٌ كَبِيرٌ", "bay·tun ka·bīr", "a big house", {"for_voice": True}),
                        ("الْبَيْتُ كَبِيرٌ.", "ʾal-bay·tu ka·bīr", "The house is big.", {"for_voice": True}),
                        ("الْبَيْتُ الْكَبِيرُ", "ʾal-bay·tul-ka·bīr", "the big house", {"for_voice": True}),
                    ],
                    [
                        ("هَذَا كِتَابٌ.", "hā·dhā ki·tāb", "This is a book.", {"for_voice": True}),
                        ("هَذَا الْكِتَابُ", "hā·dhal-ki·tāb", "this book … (a phrase: the sentence must go on)", {"for_voice": True}),
                        ("هَذَا هُوَ الْكِتَابُ.", "hā·dhā hu·wal-ki·tāb", "This is the book. (هُوَ splits it into a sentence)", {"for_voice": True}),
                    ],
                ],
            },
            {
                "rule": "Inside a word, a doubled consonant or a long vowel makes a different word. These are the same skill as the sun letters: hold time, not an extra sound.",
                "examples": [],
                "pairs": [
                    [
                        ("هَذَا حَمَامٌ.", "hā·dhā ḥa·mām", "These are pigeons.", {"for_voice": True}),
                        ("هَذَا حَمَّامٌ.", "hā·dhā ḥam·mām", "This is a bathroom.", {"for_voice": True}),
                    ],
                    [
                        ("دَرَسَ أَحْمَدُ النَّحْوَ.", "da·ra·sa ʾaḥ·ma·dun-naḥw", "Ahmad studied grammar.", {"for_voice": True}),
                        ("دَرَّسَ أَحْمَدُ النَّحْوَ.", "dar·ra·sa ʾaḥ·ma·dun-naḥw", "Ahmad taught grammar.", {"for_voice": True}),
                    ],
                    [
                        ("قَتَلَ الْجُنُودُ الْعَدُوَّ.", "qa·ta·lal-ju·nū·dul-ʿa·duww", "The soldiers killed the enemy.", {"for_voice": True}),
                        ("قَاتَلَ الْجُنُودُ الْعَدُوَّ.", "qā·ta·lal-ju·nū·dul-ʿa·duww", "The soldiers fought the enemy. (long ā)", {"for_voice": True}),
                    ],
                ],
            },
            {
                "rule": "Short vowels alone can change who acts or whether the verb is passive. They survive inside a phrase, so listen in the middle of the sentence, not at its end.",
                "examples": [],
                "pairs": [
                    [
                        ("كَتَبْتُ الرِّسَالَةَ.", "ka·tab·tur-ri·sā·la(h)", "I wrote the letter.", {"for_voice": True}),
                        ("كَتَبْتَ الرِّسَالَةَ.", "ka·tab·tar-ri·sā·la(h)", "You (m.) wrote the letter.", {"for_voice": True}),
                        ("كَتَبَتِ الرِّسَالَةَ.", "ka·ta·ba·tir-ri·sā·la(h)", "She wrote the letter. (one syllable more)", {"for_voice": True}),
                    ],
                    [
                        ("كَتَبَ الصَّحَفِيُّ الْمَقَالَ.", "ka·ta·baṣ-ṣa·ḥa·fiy·yul-ma·qāl", "The journalist wrote the article.", {"for_voice": True}),
                        ("كُتِبَ الْمَقَالُ أَمْسِ.", "ku·ti·bal-ma·qā·lu ʾams", "The article was written yesterday. (u–i)", {"for_voice": True}),
                    ],
                ],
            },
            {
                "rule": "Some differences disappear in speech. At a pause -tu and -ta both drop, so “I wrote” and “you wrote” sound alike; the pronoun or the situation decides. In spontaneous speech most case endings go the same way (play this one with no endings): word order and meaning carry who did what, and the brain fills in what the grammar requires.",
                "examples": [],
                "pairs": [
                    [
                        ("أَنَا كَتَبْتُ.", "ʾa·nā ka·tabt", "I wrote.", {"for_voice": True}),
                        ("أَنْتَ كَتَبْتَ.", "ʾan·ta ka·tabt", "You wrote. (at a pause the verb sounds the same)", {"for_voice": True}),
                    ],
                    [
                        ("رَأَيْتُ الْمُعَلِّمَ فِي السُّوقِ.", "ra·ʾay·tul-mu·ʿal·li·ma fis-sūq", "I saw the teacher in the market.", {"for_voice": True, "spoken": ("رَأَيْتِ لْمُعَلِّمْ فِسُّوقْ.", "ra·ʾay·til-mu·ʿal·lim fis-sūq")}),
                    ],
                ],
            },
        ],
    },
    {
        "id": "who-did-what",
        "title": "Who did what? Subject, object and attached pronouns",
        "rules": [
            {
                "rule": "An attached object pronoun (-hu, -hā, -nī, -ka, -hum) sits directly on the verb. "
                        "When you hear or see one on the verb, the noun that follows is the subject, not the object.",
                "examples": [
                    ("أَخْبَرَ أُخْتَهُ بِالْخَبَرِ.",
                     "ʾakh·ba·ra ʾukh·ta·hū bil-kha·bar",
                     "He told his sister the news. (no object pronoun on verb → sister is object)",
                     {"for_voice": True}),
                    ("أَخْبَرَتْهُ أُخْتُهُ بِالْخَبَرِ.",
                     "ʾakh·ba·rat·hu ʾukh·tu·hū bil-kha·bar",
                     "His sister told him the news. (-at-hu = she…him → sister is subject)",
                     {"for_voice": True}),
                    ("رَأَى صَدِيقَهُ فِي الشَّارِعِ.",
                     "ra·ʾā ṣa·dī·qa·hū fish-shā·riʿ",
                     "He saw his friend in the street.",
                     {"for_voice": True}),
                    ("رَآهُ صَدِيقُهُ فِي الشَّارِعِ.",
                     "ra·ʾā·hu ṣa·dī·qu·hū fish-shā·riʿ",
                     "His friend saw him in the street.",
                     {"for_voice": True}),
                ],
            },
            {
                "rule": "Before an object pronoun, the verb's subject ending stays clearly audible (-tu-hā 'I…her' "
                        "vs. -at-nī 'she…me'). And on أَب / أَخ (father / brother), the long vowel itself marks "
                        "case even in unvocalized text: أَخُوهُ (subject) vs. أَخَاهُ (object).",
                "examples": [
                    ("يَنْتَظِرُ أَخَاهُ أَمَامَ الْبَابِ.",
                     "yan·ta·ẓi·ru ʾa·khā·hu ʾa·mā·mal-bāb",
                     "He is waiting for his brother in front of the door. (akhā-hu = object)",
                     {"for_voice": True}),
                    ("يَنْتَظِرُهُ أَخُوهُ أَمَامَ الْبَابِ.",
                     "yan·ta·ẓi·ru·hū ʾa·khū·hu ʾa·mā·mal-bāb",
                     "His brother is waiting for him in front of the door. (-hu + akhū-hu = subject)",
                     {"for_voice": True}),
                    ("سَاعَدْتُهَا فِي الْعَمَلِ.",
                     "sā·ʿad·tu·hā fil-ʿa·mal",
                     "I helped her at work. (-tu-hā)",
                     {"for_voice": True}),
                    ("سَاعَدَتْنِي فِي الْعَمَلِ.",
                     "sā·ʿa·dat·nī fil-ʿa·mal",
                     "She helped me at work. (-at-nī)",
                     {"for_voice": True}),
                ],
            },
        ],
    },
    {
        "id": "verb-noun-voice",
        "title": "Verb vs. noun, passive, and the u- prefix",
        "rules": [
            {
                "rule": "Unvocalized, many core roots spell a past verb and a noun identically (عمل، علم، حكم، نظر، بحث). "
                        "By ear, listen for the vowel melody (faʿala verb vs. faʿl / fiʿl / fuʿl noun). "
                        "In unvocalized text, check the left/right frame: الـ or a preposition marks a noun; "
                        "a following subject or قَدْ / لَمْ marks a verb.",
                "examples": [
                    ("عَمِلَ الرَّجُلُ فِي الْمَكْتَبِ.",
                     "ʿa·mi·lar-ra·ju·lu fil-mak·tab",
                     "The man worked in the office. (verb: ʿamila)",
                     {"for_voice": True}),
                    ("بَعْدَ الْعَمَلِ عَادَ إِلَى الْبَيْتِ.",
                     "baʿ·dal-ʿa·ma·li ʿā·da ʾi·lal-bayt",
                     "After work he returned home. (noun: al-ʿamal)",
                     {"for_voice": True}),
                    ("حَكَمَ الْقَاضِي بِالْعَدْلِ.",
                     "ḥa·ka·mal-qā·ḍī bil-ʿadl",
                     "The judge ruled with justice. (verb: ḥakama)",
                     {"for_voice": True}),
                    ("صَدَرَ الْحُكْمُ الْيَوْمَ.",
                     "ṣa·da·ral-ḥuk·mul-yawm",
                     "The ruling was issued today. (noun: al-ḥukm)",
                     {"for_voice": True}),
                ],
            },
            {
                "rule": "A u- prefix on a present verb (yu- / tu- / nu- / ʾu-) is a huge listening cue: it marks "
                        "Forms II, III, IV active OR any passive verb (yu-…-a-). Form I active verbs always open "
                        "with a- (ya- / ta- / na- / ʾa-). In past passive, listen for the sharp u–i melody "
                        "(kutiba, ʾukhidha, wujida).",
                "examples": [
                    ("أَعْلَمُ الْحَقِيقَةَ جَيِّدًا.",
                     "ʾaʿ·la·mul-ḥa·qī·qa·ta jay·yi·dan",
                     "I know the truth well. (Form I: ʾa-)",
                     {"for_voice": True}),
                    ("أُعْلِنُ الْخَبَرَ الْآنَ.",
                     "ʾuʿ·li·nul-kha·ba·ral-ʾān",
                     "I announce the news now. (Form IV: ʾu-)",
                     {"for_voice": True}),
                    ("كَتَبَ الصَّحَفِيُّ الْمَقَالَ.",
                     "ka·ta·baṣ-ṣa·ḥa·fiy·yul-ma·qāl",
                     "The journalist wrote the article. (active: kataba)",
                     {"for_voice": True}),
                    ("كُتِبَ الْمَقَالُ قَبْلَ سَنَةٍ.",
                     "ku·ti·bal-ma·qā·lu qab·la sa·na(h)",
                     "The article was written a year ago. (passive: kutiba)",
                     {"for_voice": True}),
                    ("يَعْتَبِرُ النَّاسُ هَذَا مُهِمًّا.",
                     "yaʿ·ta·bi·run-nā·su hā·dhā mu·him·man",
                     "People consider this important. (active: yaʿtabiru)",
                     {"for_voice": True}),
                    ("يُعْتَبَرُ هَذَا الْكِتَابُ مُهِمًّا.",
                     "yuʿ·ta·ba·ru hā·dhal-ki·tā·bu mu·him·man",
                     "This book is considered important. (passive: yuʿtabaru)",
                     {"for_voice": True}),
                ],
            },
        ],
    },
    {
        "id": "person-negation",
        "title": "Person, number and negation by ear",
        "rules": [
            {
                "rule": "Past-tense endings (-tu, -ta, -ti, -at, -nā, -ū) carry the subject on their own. "
                        "When another word follows (ʾarsaltu laka vs. ʾarsalat laka), the short vowel stays clear.",
                "examples": [
                    ("أَرْسَلْتُ لَكَ الرِّسَالَةَ.",
                     "ʾar·sal·tu la·kar-ri·sā·la(h)",
                     "I sent you the letter. (-tu)",
                     {"for_voice": True}),
                    ("أَرْسَلَتْ لَكَ الرِّسَالَةَ.",
                     "ʾar·sa·lat la·kar-ri·sā·la(h)",
                     "She sent you the letter. (-at)",
                     {"for_voice": True}),
                    ("أَرْسَلْنَا لَكَ الرِّسَالَةَ.",
                     "ʾar·sal·nā la·kar-ri·sā·la(h)",
                     "We sent you the letter. (-nā)",
                     {"for_voice": True}),
                    ("أَرْسَلُوا لَكَ الرِّسَالَةَ.",
                     "ʾar·sa·lū la·kar-ri·sā·la(h)",
                     "They sent you the letter. (-ū)",
                     {"for_voice": True}),
                ],
            },
            {
                "rule": "Three tiny negation particles completely flip the tense of a present verb: "
                        "لَمْ + present = past ('did not'); لَنْ + present = future ('will not'); "
                        "لَا + present = present/general ('does not'). Missing one syllable flips the timeline.",
                "examples": [
                    ("لَمْ يَصِلِ الْقِطَارُ بَعْدُ.",
                     "lam ya·ṣi·lil-qi·ṭā·ru baʿd",
                     "The train has not arrived yet. (past: lam)",
                     {"for_voice": True}),
                    ("لَنْ يَصِلَ الْقِطَارُ الْيَوْمَ.",
                     "lan ya·ṣi·lal-qi·ṭā·rul-yawm",
                     "The train will not arrive today. (future: lan)",
                     {"for_voice": True}),
                    ("لَا يَصِلُ الْقِطَارُ إِلَى هُنَا.",
                     "lā ya·ṣi·lul-qi·ṭā·ru ʾi·lā hu·nā",
                     "The train does not reach here. (present: lā)",
                     {"for_voice": True}),
                ],
            },
        ],
    },
    {
        "id": "skeleton-chunks",
        "title": "MSA skeleton chunks: verb+preposition & discourse pivots",
        "rules": [
            {
                "rule": "In real MSA books and podcasts, a small core of high-frequency verbs take their meaning "
                        "from a fixed preposition. Hearing verb + preposition as one chunk prevents misleading "
                        "bare-lemma guesses (قَامَ 'stand up' vs. قَامَ بِـ 'carry out'; حَصَلَ 'happen' vs. حَصَلَ عَلَى 'obtain').",
                "examples": [
                    ("قَامَ الْفَرِيقُ بِرِحْلَةٍ طَوِيلَةٍ.",
                     "qā·mal-fa·rī·qu bi·riḥ·la·tin ṭa·wī·la(h)",
                     "The team carried out a long journey. (قَامَ بِـ = carry out)",
                     {"for_voice": True}),
                    ("حَصَلَ الطَّالِبُ عَلَى شَهَادَةٍ جَدِيدَةٍ.",
                     "ḥa·ṣa·laṭ-ṭā·li·bu ʿa·lā sha·hā·da·tin ja·dī·da(h)",
                     "The student obtained a new degree. (حَصَلَ عَلَى = obtain)",
                     {"for_voice": True}),
                    ("أَدَّى الْقَرَارُ إِلَى تَغْيِيرٍ كَبِيرٍ.",
                     "ʾad·dal-qa·rā·ru ʾi·lā tagh·yī·rin ka·bīr",
                     "The decision led to a big change. (أَدَّى إِلَى = lead to)",
                     {"for_voice": True}),
                    ("تَمَكَّنَ مِنْ فَهْمِ النَّصِّ بِسُهُولَةٍ.",
                     "ta·mak·ka·na min fah·min-naṣ·ṣi bi·su·hū·la(h)",
                     "He managed to understand the text easily. (تَمَكَّنَ مِنْ = manage to)",
                     {"for_voice": True}),
                    ("أَشَارَ التَّقْرِيرُ إِلَى مُشْكِلَةٍ مُهِمَّةٍ.",
                     "ʾa·shā·rat-taq·rī·ru ʾi·lā mush·ki·la·tin mu·him·ma(h)",
                     "The report pointed to an important problem. (أَشَارَ إِلَى = point out)",
                     {"for_voice": True}),
                    ("تَعَلَّقَ الْأَمْرُ بِتَارِيخِ الْمَدِينَةِ.",
                     "ta·ʿal·la·qal-ʾam·ru bi·tā·rī·khil-ma·dī·na(h)",
                     "The matter was related to the city's history. (تَعَلَّقَ بِـ = relate to)",
                     {"for_voice": True}),
                    ("بَحَثَ عَنِ الْكِتَابِ ثُمَّ بَحَثَ فِي الْمَوْضُوعِ.",
                     "ba·ḥa·tha ʿa·nil-ki·tā·bi thum·ma ba·ḥa·tha fil-maw·ḍūʿ",
                     "He searched for the book, then researched the topic. (عَنْ look for vs. فِي investigate)",
                     {"for_voice": True}),
                ],
            },
            {
                "rule": "Discourse pivots signal turns inside long MSA sentences (غَيْرَ أَنَّ / إِلَّا أَنَّ 'however', "
                        "رَغْمَ أَنَّ 'although', مِمَّا 'which (as a result)', لَا بُدَّ مِنْ 'must'). "
                        "Catching the pivot tells you the structure of the next clause before its content words arrive.",
                "examples": [
                    ("حَاوَلَ كَثِيرًا، غَيْرَ أَنَّهُ لَمْ يَنْجَحْ.",
                     "ḥā·wa·la ka·thī·ran, ghay·ra ʾan·na·hū lam yan·jaḥ",
                     "He tried a lot; however, he did not succeed. (غَيْرَ أَنَّ = however)",
                     {"for_voice": True}),
                    ("رَغْمَ أَنَّ الطَّرِيقَ طَوِيلٌ، وَصَلْنَا مُبَكِّرًا.",
                     "ragh·ma ʾan·naṭ-ṭa·rī·qa ṭa·wī·lun, wa·ṣal·nā mu·bak·ki·ran",
                     "Although the road is long, we arrived early. (رَغْمَ أَنَّ = although)",
                     {"for_voice": True}),
                    ("تَأَخَّرَ الْقِطَارُ، مِمَّا أَدَّى إِلَى قَلَقِ النَّاسِ.",
                     "ta·ʾakh·kha·ral-qi·ṭā·ru, mim·mā ʾad·dā ʾi·lā qa·la·qin-nās",
                     "The train was delayed, which led to people's worry. (مِمَّا أَدَّى إِلَى = which led to)",
                     {"for_voice": True}),
                    ("لَا بُدَّ مِنَ الْعَمَلِ الْيَوْمَ.",
                     "lā bud·da mi·nal-ʿa·ma·lil-yawm",
                     "It is necessary to work today. (لَا بُدَّ مِنْ = must)",
                     {"for_voice": True}),
                ],
            },
        ],
    },
]
