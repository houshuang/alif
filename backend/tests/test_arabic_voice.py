from app.services.arabic_voice import for_voice, pausal


def test_last_word_is_pausal():
    assert for_voice("كَتَبَ الْوَلَدُ دَرْسًا طَوِيلًا وَنَامَ مُبَكِّرًا فِي غُرْفَةٍ صَغِيرَةٍ.") == \
        "كَتَبَ الْوَلَدُ دَرْساً طَوِيلاً وَنَامَ مُبَكِّراً فِي غُرْفَةٍ صَغِيرَهْ."
    assert for_voice("عِنْدِي كِتَابٌ.") == "عِنْدِي كِتَابْ."


def test_pausal_al_word_gets_no_sukun():
    # A sukun makes the voice restart the word with a glottal stop (irtafaʿa ʾath-thaman).
    assert for_voice("اِرْتَفَعَ الثَّمَنُ.") == "اِرْتَفَعَ الثَّمَن."
    assert pausal("وَالْبَيْتِ") == "وَالْبَيْت"
    assert pausal("لِلْبَيْتِ") == "لِلْبَيْتْ"


def test_ta_marbuta_shadda_hamza_and_long_vowels():
    assert pausal("رِسَالَةً") == "رِسَالَهْ"
    assert pausal("الْمَدْرَسَةِ") == "الْمَدْرَسَهْ"
    assert pausal("ظِلٍّ") == "ظِلّْ"
    assert pausal("الْحَقَّ") == "الْحَقّْ"
    assert pausal("هَادِئٌ") == "هَادِئٌ"
    assert pausal("هُنَا") == "هُنَا"
    assert pausal("أَخِي") == "أَخِي"


def test_pause_inside_sentence_and_tanwin_after_alif():
    assert for_voice("نَعَمْ، أَنَا مَشْغُولٌ جِدًّا") == "نَعَمْ، أَنَا مَشْغُولٌ جِدّاً"
    assert for_voice("قَالَ الرَّجُلُ، ثُمَّ خَرَجَ.") == "قَالَ الرَّجُل، ثُمَّ خَرَجْ."


def test_article_detection():
    from app.services.arabic_voice import has_article
    for word in ("الْبَيْتُ", "الشَّمْسُ", "وَالْبَيْتِ", "بِالسَّيَّارَةِ", "فَالطَّالِبُ", "الِاجْتِمَاعُ", "«الْبَيْتِ", "المَشْرُوعُ", "العَمُّ"):
        assert has_article(word), word
    for word in ("وَالِدٌ", "لِلْبَيْتِ", "أَلَمٌ"):
        assert not has_article(word), word


def test_reviewed_pausal_cases():
    assert pausal("مَقْهًى") == "مَقْهَى"          # read maqhan otherwise
    assert pausal("حُلْوٌ") == "حُلْوٌ"            # حُلْوْ was read ḥulū
    assert pausal("هُوَ") == "هُوَ"
    assert pausal("يَمْشِي") == "يَمْشِي"
    assert for_voice("«قَالَ الْوَلَدُ»") == "«قَالَ الْوَلَد»"
    assert for_voice("خَرَجَ مِنَ الْبَيْتِ … ثُمَّ عَادَ .") == "خَرَجَ مِنَ الْبَيْت … ثُمَّ عَادْ ."
