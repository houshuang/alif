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
]
