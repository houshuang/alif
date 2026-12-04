"""Content of the listening phonology page: rules with audio examples.

Each example: (arabic, heard, english). `heard` is a transliteration of how the phrase is
spoken, with the syllables that cross word boundaries joined. Examples with audio=False are
described only: the free Edge voice does not reliably produce them.
"""

TITLE = "How Arabic words join when spoken"

SECTIONS = [
    {
        "id": "boundaries",
        "title": "Where a word starts",
        "rules": [
            {
                "rule": "Every Arabic word begins with a consonant (a glottal stop ء counts). A vowel you hear "
                        "at the start of a chunk belongs to the end of the word before it. Syllables run across "
                        "word boundaries, so listen for the consonant that starts each word.",
                "examples": [
                    ("كَتَبَ الْوَلَدُ الدَّرْسَ.", "ka·ta·bal·wa·la·dud·dars", "The boy wrote the lesson."),
                    ("ذَهَبَتْ أُخْتِي إِلَى الْمَدْرَسَةِ.", "dha·ha·bat·ʾukh·tī·ʾi·lal·mad·ra·sa(h)", "My sister went to school."),
                ],
            },
        ],
    },
    {
        "id": "wasl",
        "title": "The alif that disappears (hamzat al-waṣl)",
        "rules": [
            {
                "rule": "The alif of al- (and of a few other words) is only pronounced at the start of an "
                        "utterance. After a vowel it disappears, and the previous word's vowel runs straight "
                        "into the l. A long vowel before it becomes short: fī → fi, ilā → ila, hādhā → hādha.",
                "examples": [
                    ("الْبَيْتُ كَبِيرٌ.", "al-bay·tu ka·bīr", "The house is big. (start: the alif is heard)"),
                    ("أَنَا فِي الْبَيْتِ.", "ʾa·nā fil-bayt", "I am in the house."),
                    ("هَذَا الْكِتَابُ جَدِيدٌ.", "hā·dhal-ki·tā·bu ja·dīd", "This book is new."),
                    ("ذَهَبْنَا إِلَى الْبَحْرِ.", "dha·hab·nā ʾi·lal-baḥr", "We went to the sea."),
                ],
            },
            {
                "rule": "The same alif starts verb forms VII–X, their verbal nouns, and the words ابْن، اسْم، "
                        "امْرَأَة، اثْنَان. Inside a sentence the alif drops and the word seems to start with two "
                        "consonants that cling to the previous vowel.",
                "examples": [
                    ("ثُمَّ انْتَظَرْنَا قَلِيلًا.", "thum·man·ta·ẓar·nā qa·lī·lā(n)", "Then we waited a little."),
                    ("وَاسْتَمَعَ إِلَى الْأَخْبَارِ.", "was·ta·ma·ʿa ʾi·lal-ʾakh·bār", "And he listened to the news."),
                    ("وَاسْمُهُ أَحْمَدُ.", "was·mu·hū ʾaḥ·mad", "And his name is Ahmad."),
                ],
            },
            {
                "rule": "If the previous word ends in a consonant (sukūn), a short helping vowel is added so "
                        "the two can join: usually i, but a after مِنْ and u after -hum / -kum / -tum.",
                "examples": [
                    ("خَرَجَ مِنَ الْبَيْتِ.", "kha·ra·ja mi·nal-bayt", "He went out of the house. (min → mina)"),
                    ("سَأَلَ عَنِ الطَّرِيقِ.", "sa·ʾa·la ʿa·niṭ-ṭa·rīq", "He asked about the way. (ʿan → ʿani)"),
                    ("قَالَتِ الْبِنْتُ نَعَمْ.", "qā·la·til-bin·tu na·ʿam", "The girl said yes. (qālat → qālati)"),
                    ("لَمْ يَكُنِ الْجَوُّ بَارِدًا.", "lam ya·ku·nil-jaw·wu bā·ri·dā(n)", "The weather was not cold. (yakun → yakuni)"),
                    ("عَلَيْكُمُ السَّلَامُ.", "ʿa·lay·ku·mus-sa·lām", "And peace be upon you. (kum → kumu)"),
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
                        "doubled instead. al-nās is said an-nās (the ln → nn you heard). Before the other letters "
                        "(moon letters) the l is heard.",
                "examples": [
                    ("النَّاسُ هُنَا.", "an-nā·su hu·nā", "The people are here."),
                    ("الشَّمْسُ حَارَّةٌ.", "ash-sham·su ḥār·ra(h)", "The sun is hot."),
                    ("الرَّجُلُ يَقْرَأُ.", "ar-ra·ju·lu yaq·raʾ", "The man is reading."),
                    ("الْقَمَرُ جَمِيلٌ.", "al-qa·ma·ru ja·mīl", "The moon is beautiful. (moon letter: l heard)"),
                ],
            },
            {
                "rule": "Together with the disappearing alif, a whole al- can shrink to a doubled consonant "
                        "glued to the previous vowel. With لِ (for, to) the article becomes lil- or li + doubling.",
                "examples": [
                    ("اشْتَرَيْتُ خُبْزًا مِنَ السُّوقِ.", "ish·ta·ray·tu khub·zan mi·nas-sūq", "I bought bread at the market."),
                    ("ذَهَبَ إِلَى النَّهْرِ.", "dha·ha·ba ʾi·lan-nahr", "He went to the river."),
                    ("هَذَا لِلنَّاسِ.", "hā·dhā lin-nās", "This is for the people."),
                ],
            },
        ],
    },
    {
        "id": "linking",
        "title": "Linking and pause",
        "rules": [
            {
                "rule": "ة (tāʾ marbūṭa) is heard as -a at a pause, but as -at- when an ending follows, "
                        "including in a possessive chain.",
                "examples": [
                    ("هَذِهِ مَدِينَةٌ كَبِيرَةٌ.", "hā·dhi·hī ma·dī·na·tun ka·bī·ra", "This is a big city."),
                    ("مَدِينَةُ الْقُدْسِ قَدِيمَةٌ.", "ma·dī·na·tul-quds qa·dī·ma", "The city of Jerusalem is old."),
                ],
            },
            {
                "rule": "Before a pause (end of a sentence, a comma, a breath) the final short vowel is dropped: "
                        "kitābun → kitāb, madrasatun → madrasa(h). Every transliteration on this page shows the last "
                        "word that way. -an is the exception: careful speakers say a long -ā (kitābā), many "
                        "speakers and this voice keep -an. (ā(n) below means either.)",
                "examples": [
                    ("عِنْدِي كِتَابٌ.", "ʿin·dī ki·tāb", "I have a book."),
                    ("اشْتَرَيْتُ كِتَابًا.", "ish·ta·ray·tu ki·tā·bā / ki·tā·ban", "I bought a book."),
                ],
            },
            {
                "rule": "In careful reading (news, Quran) n and tanwīn also blend into some following "
                        "consonants: مِنْ رَبِّهِ mir-rabbihi, مَنْ يَقُولُ may-yaqūlu (nasal), مِنْ بَعْدِ mim baʿdi. "
                        "Conversation rarely does this, and the app voice usually does not either.",
                "examples": [],
            },
        ],
    },
    {
        "id": "endings",
        "title": "Endings worth predicting",
        "rules": [
            {
                "rule": "After a preposition the noun ends in -i (indefinite -in). Hearing -i before the next "
                        "word tells you a preposition phrase is going on.",
                "examples": [
                    ("جَلَسَ فِي غُرْفَةٍ صَغِيرَةٍ.", "ja·la·sa fī ghur·fa·tin ṣa·ghī·ra", "He sat in a small room."),
                    ("ذَهَبْتُ مَعَ صَدِيقِي.", "dha·hab·tu ma·ʿa ṣa·dī·qī", "I went with my friend."),
                ],
            },
            {
                "rule": "X of Y (iḍāfa): the first noun has no al- and no -n; the second ends in -i. "
                        "bābu l-bayti = the door of the house.",
                "examples": [
                    ("بَابُ الْبَيْتِ مَفْتُوحٌ.", "bā·bul-bay·ti maf·tūḥ", "The door of the house is open."),
                    ("قَرَأْتُ كِتَابَ الْأُسْتَاذِ.", "qa·raʾ·tu ki·tā·bal-ʾus·tādh", "I read the teacher's book."),
                ],
            },
            {
                "rule": "Subject -u, object -a. Arabic often puts the verb first, so the endings tell you "
                        "who did what when the order is unusual.",
                "examples": [
                    ("قَرَأَ الطَّالِبُ الرِّسَالَةَ.", "qa·ra·ʾaṭ-ṭā·li·bur-ri·sā·la(h)", "The student read the letter."),
                    ("قَرَأَ الرِّسَالَةَ الطَّالِبُ.", "qa·ra·ʾar-ri·sā·la·taṭ-ṭā·lib", "The student read the letter (object first)."),
                ],
            },
            {
                "rule": "Indefinite nouns add -n: -un, -an, -in. The -an ending is written with an alif and is "
                        "kept even in casual speech: adverbs, greetings, and indefinite objects.",
                "examples": [
                    ("شُكْرًا جَزِيلًا.", "shuk·ran ja·zī·lā(n)", "Thank you very much."),
                    ("أَنَا مَشْغُولٌ جِدًّا الْيَوْمَ.", "ʾa·nā mash·ghū·lun jid·dan al-yawm", "I am very busy today."),
                ],
            },
            {
                "rule": "An adjective copies its noun's ending and definiteness, so you hear the same ending "
                        "twice in a row.",
                "examples": [
                    ("الْبَيْتُ الْكَبِيرُ قَدِيمٌ.", "al-bay·tul-ka·bī·ru qa·dīm", "The big house is old."),
                    ("سَكَنَ فِي بَيْتٍ كَبِيرٍ.", "sa·ka·na fī bay·tin ka·bīr", "He lived in a big house."),
                ],
            },
            {
                "rule": "After إِنَّ / أَنَّ the subject takes -a; after كَانَ the predicate takes -a. "
                        "So -a on a subject-like noun often means one of these came before.",
                "examples": [
                    ("إِنَّ الْجَوَّ جَمِيلٌ.", "ʾin·nal-jaw·wa ja·mīl", "The weather is indeed nice."),
                    ("كَانَ الْجَوُّ جَمِيلًا.", "kā·nal-jaw·wu ja·mī·lā(n)", "The weather was nice."),
                ],
            },
            {
                "rule": "Present verbs end in -u; after أَنْ / لَنْ in -a; after لَمْ the vowel goes. Plural "
                        "-ūna loses its -na after these particles.",
                "examples": [
                    ("هُوَ يَكْتُبُ رِسَالَةً.", "hu·wa yak·tu·bu ri·sā·la(h)", "He is writing a letter."),
                    ("لَنْ يَكْتُبَ الْيَوْمَ.", "lan yak·tu·bal-yawm", "He will not write today."),
                    ("لَمْ يَكْتُبْ شَيْئًا.", "lam yak·tub shay·ʾā", "He wrote nothing."),
                    ("هُمْ لَمْ يَكْتُبُوا.", "hum lam yak·tu·bū", "They did not write."),
                ],
            },
            {
                "rule": "Sound plurals: -ūna as subject, -īna otherwise. Duals: -āni / -ayni. These are long "
                        "and survive in speech, so they are good anchors.",
                "examples": [
                    ("الْمُعَلِّمُونَ هُنَا.", "al-mu·ʿal·li·mū·na hu·nā", "The teachers are here."),
                    ("تَكَلَّمْتُ مَعَ الْمُعَلِّمِينَ.", "ta·kal·lam·tu ma·ʿal-mu·ʿal·li·mīn", "I spoke with the teachers."),
                ],
            },
            {
                "rule": "A pronoun suffix sits after the case vowel: kitābu-hu, kitāba-hu, kitābi-hi "
                        "(-hu becomes -hi after i).",
                "examples": [
                    ("كِتَابُهُ جَدِيدٌ.", "ki·tā·bu·hū ja·dīd", "His book is new."),
                    ("قَرَأْتُ كِتَابَهُ.", "qa·raʾ·tu ki·tā·bah", "I read his book."),
                    ("نَظَرْتُ فِي كِتَابِهِ.", "na·ẓar·tu fī ki·tā·bih", "I looked in his book."),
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
                        "stood before a pause. What stays: -an adverbs and greetings, verb person endings "
                        "(dhahabtu “I went” keeps its -tu), plural and dual endings, pronoun suffixes, the helping vowels and "
                        "the al- blends. News bulletins and audiobooks keep most endings inside a phrase. Easy "
                        "Listening alternates: cards marked “no endings” are played the spontaneous way.",
                "examples": [
                    ("ذَهَبْتُ إِلَى السُّوقِ وَاشْتَرَيْتُ خُبْزًا.", "dha·hab·tu ʾi·las-sūq wash·ta·ray·tu khub·zan", "I went to the market and bought bread. (spoken)"),
                ],
            },
        ],
    },
]
