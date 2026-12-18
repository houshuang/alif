from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Text, Float, DateTime, ForeignKey, JSON, Boolean,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import relationship, validates

from app.database import Base


class Root(Base):
    __tablename__ = "roots"

    root_id = Column(Integer, primary_key=True, autoincrement=True)
    root = Column(Text, unique=True, nullable=False)  # e.g. "ك.ت.ب"
    core_meaning_en = Column(Text)
    productivity_score = Column(Integer, default=0)
    enrichment_json = Column(JSON, nullable=True)

    lemmas = relationship("Lemma", back_populates="root")


class Lemma(Base):
    __tablename__ = "lemmas"

    lemma_id = Column(Integer, primary_key=True, autoincrement=True)
    lemma_ar = Column(Text, nullable=False)        # diacritized
    lemma_ar_bare = Column(Text, nullable=False)    # stripped
    root_id = Column(Integer, ForeignKey("roots.root_id"), nullable=True)
    pos = Column(String(20))
    gloss_en = Column(Text)
    frequency_rank = Column(Integer)
    cefr_level = Column(String(2))
    source = Column(String(50))
    transliteration_ala_lc = Column(Text)
    audio_url = Column(Text)

    grammar_features_json = Column(JSON, nullable=True)
    forms_json = Column(JSON, nullable=True)
    example_ar = Column(Text, nullable=True)
    example_en = Column(Text, nullable=True)
    canonical_lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=True)
    source_story_id = Column(Integer, ForeignKey("stories.id"), nullable=True)
    word_category = Column(String(20), nullable=True)  # NULL=standard, proper_name, onomatopoeia
    # NULL falls back to surface spelling; False explicitly preserves a
    # lexical content homograph (e.g. أُمّ "mother" vs أم "or").
    function_word_override = Column(Boolean, nullable=True)
    thematic_domain = Column(String(30), nullable=True)
    etymology_json = Column(JSON, nullable=True)
    # Review word panel: derivation chain, form glosses, set phrases (word_card.py)
    word_card_json = Column(JSON, nullable=True)
    memory_hooks_json = Column(JSON, nullable=True)
    wazn = Column(String(30), nullable=True, index=True)  # e.g. "fa'il", "maf'ul", "form_1"
    wazn_meaning = Column(Text, nullable=True)  # e.g. "doer/agent", "object/patient"
    forms_translit_json = Column(JSON, nullable=True)  # ALA-LC transliteration per form key
    gates_completed_at = Column(DateTime, nullable=True)  # set by run_quality_gates(); NULL = ungated
    decomposition_note = Column(JSON, nullable=True)  # audit metadata from lemma-decomposition audit (Step 4b+)
    # Register/dialect provenance for words discovered from external text (e.g. the
    # Bookifier glossary path importing dialectal/colloquial/vulgar vocabulary). NULL
    # for the standard MSA curriculum. register: neutral|literary|colloquial|vulgar|clinical
    register = Column(String(20), nullable=True)
    dialect = Column(String(20), nullable=True)  # msa|gulf|egyptian|levantine|mixed

    @validates("lemma_ar_bare")
    def _normalize_bare(self, key, value):
        """Normalize alef variants (أإآٱ→ا) on write to prevent lookup mismatches."""
        if value:
            value = value.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ٱ", "ا")
        return value

    root = relationship("Root", back_populates="lemmas")
    canonical_lemma = relationship("Lemma", remote_side="Lemma.lemma_id", foreign_keys=[canonical_lemma_id])
    source_story = relationship("Story", foreign_keys=[source_story_id])
    knowledge = relationship("UserLemmaKnowledge", back_populates="lemma", uselist=False)
    reviews = relationship("ReviewLog", back_populates="lemma")
    story_words = relationship("StoryWord", back_populates="lemma")


@event.listens_for(Lemma, "before_insert")
def _ensure_proper_name_category(mapper, connection, target):
    # `pos` and `word_category` independently encode "is this a proper noun" and
    # used to drift apart silently — `pos='noun_prop'` lemmas with NULL
    # word_category leaked past the proper-name filters in word_selector,
    # sentence_selector, and sentence_review_service, producing intro cards for
    # country/city/personal names. Guarantee they agree at insert time.
    if target.pos == "noun_prop" and target.word_category is None:
        target.word_category = "proper_name"


class UserLemmaKnowledge(Base):
    __tablename__ = "user_lemma_knowledge"

    id = Column(Integer, primary_key=True, autoincrement=True)
    lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), unique=True, nullable=False)
    knowledge_state = Column(String(20), default="new", index=True)  # new/encountered/acquiring/learning/known/lapsed/suspended
    # Attention is independent of memory and durable source provenance.
    attention_disposition = Column(String(20), nullable=False, default="maintain", server_default="maintain", index=True)
    attention_reason = Column(Text, nullable=True)
    attention_updated_at = Column(DateTime, nullable=True)
    fsrs_card_json = Column(JSON)
    last_reviewed = Column(DateTime)
    introduced_at = Column(DateTime, nullable=True)
    times_seen = Column(Integer, default=0)
    times_correct = Column(Integer, default=0)
    total_encounters = Column(Integer, default=0)
    distinct_contexts = Column(Integer, default=0)
    # Learning provenance: where this lemma entered the learner's curriculum.
    # Historical rows may still contain ``leech_reintro`` here; new reintro
    # episodes preserve the original provenance and use acquisition_episode_kind.
    source = Column(String(20), default="study")  # study/duolingo/encountered/textbook_scan/story_import/book/frequency_core/auto_intro/collateral
    variant_stats_json = Column(JSON, nullable=True)

    # Acquisition (Leitner 3-box) fields
    acquisition_box = Column(Integer, nullable=True)  # 1/2/3, NULL = not acquiring
    acquisition_next_due = Column(DateTime, nullable=True)
    acquisition_started_at = Column(DateTime, nullable=True)
    acquisition_episode_kind = Column(String(20), nullable=True)  # new/leech_reintro; NULL on historical rows
    graduated_at = Column(DateTime, nullable=True, index=True)
    entered_acquiring_at = Column(DateTime, nullable=True)
    leech_suspended_at = Column(DateTime, nullable=True)
    leech_count = Column(Integer, default=0, server_default="0")
    times_heard = Column(Integer, default=0, server_default="0")
    experiment_group = Column(String(30), nullable=True)
    experiment_intro_shown_at = Column(DateTime, nullable=True)

    # Generation backoff — skip words that chronically fail to produce sentences
    # so the 3h cron doesn't re-attempt them every run and crowd out viable words.
    generation_failed_count = Column(Integer, default=0, server_default="0")
    generation_backoff_until = Column(DateTime, nullable=True)

    lemma = relationship("Lemma", back_populates="knowledge")


class ReadingTarget(Base):
    """A word the learner has committed to for a specific real text.

    Targets are explicit curriculum intent, separate from memory state and from
    the automatic attention disposition: a lemma with an open target is kept
    `maintain` by the attention refresh and sorted first by new-word selection.
    `text_count` is the word's token frequency inside the target text, so the
    biggest unlocks are introduced first. Introduction still goes through
    `start_acquisition()` and its daily budget; a target never creates a card.
    """
    __tablename__ = "reading_targets"
    __table_args__ = (
        UniqueConstraint("lemma_id", "program", name="uq_reading_target_lemma_program"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=False, index=True)
    program = Column(String(60), nullable=False, index=True)  # e.g. "rijal_fi_al_shams"
    chapter = Column(Integer, nullable=True)
    text_count = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    retired_at = Column(DateTime, nullable=True)

    lemma = relationship("Lemma")


class ClipProgress(Base):
    """Learner progress through one dialect listening clip.

    Clip content and video live outside the repo in `data/clips/`; this row only
    records practice state. It never touches lemmas, FSRS or acquisition.
    """
    __tablename__ = "clip_progress"

    clip_id = Column(String(40), primary_key=True)
    stage = Column(Integer, nullable=False, default=1, server_default="1")
    pass_count = Column(Integer, nullable=False, default=0, server_default="0")
    last_passed_at = Column(DateTime, nullable=True)
    next_check_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class DialectLineState(Base):
    """Learner state for one line in Dialect Lines (TV episodes and clips).

    Lines, audio and expressions live outside the repo in `data/dialect/`; this row
    only records listening evidence. It never touches lemmas, FSRS or acquisition.
    """
    __tablename__ = "dialect_line_state"

    line_id = Column(String(64), primary_key=True)
    hard = Column(Boolean, nullable=False, default=False, server_default="0")
    plays = Column(Integer, nullable=False, default=0, server_default="0")
    arabic_reveals = Column(Integer, nullable=False, default=0, server_default="0")
    english_reveals = Column(Integer, nullable=False, default=0, server_default="0")
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class ListeningItem(Base):
    """A sentence written for the Listening Ladder, from words the learner knows well.

    Its own table, not `sentences`: these never enter reading review, and the lane never
    touches lemmas, FSRS or acquisition. `words_json` holds the verified token mapping,
    `features_json` the static difficulty features (see `listening_ladder.py`).
    """
    __tablename__ = "listening_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    arabic_text = Column(Text, nullable=False, unique=True)
    english_text = Column(Text, nullable=False)
    words_json = Column(JSON, nullable=False)
    features_json = Column(JSON, nullable=False)
    feature_version = Column(Integer, nullable=False, default=1, server_default="1")
    batch = Column(String(40), nullable=True)
    times_heard = Column(Integer, nullable=False, default=0, server_default="0")
    last_heard_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    retired_at = Column(DateTime, nullable=True)


class ListeningReview(Base):
    """One Listening Ladder card: what was played, what the model predicted, what happened."""
    __tablename__ = "listening_reviews"

    id = Column(Integer, primary_key=True, autoincrement=True)
    item_id = Column(Integer, ForeignKey("listening_items.id"), nullable=False, index=True)
    client_review_id = Column(String(64), nullable=True, unique=True)
    reviewed_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    outcome = Column(String(20), nullable=False)  # ear / ear_checked / partial / text / none
    score = Column(Float, nullable=False)
    rate = Column(Integer, nullable=False)
    replays = Column(Integer, nullable=False, default=0, server_default="0")
    missed_lemma_ids_json = Column(JSON, nullable=True)
    theta_before = Column(Float, nullable=False)
    theta_after = Column(Float, nullable=False)
    difficulty = Column(Float, nullable=False)
    predicted_p = Column(Float, nullable=False)
    features_json = Column(JSON, nullable=False)
    response_ms = Column(Integer, nullable=True)
    # The learner thought a sound in the clip was wrong; scripts/check_odd_sounds.py writes the judges' verdict.
    odd_sound = Column(Boolean, nullable=False, default=False, server_default="0")
    odd_sound_check_json = Column(JSON, nullable=True)


class ListeningState(Base):
    """The learner's Listening Ladder level (a single row, id 1)."""
    __tablename__ = "listening_state"

    id = Column(Integer, primary_key=True)
    theta = Column(Float, nullable=False)
    reviews = Column(Integer, nullable=False, default=0, server_default="0")
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class FrequencyCoreEntry(Base):
    __tablename__ = "frequency_core_entries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    core_rank = Column(Integer, unique=True, nullable=False, index=True)
    lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=True, index=True)
    lemma_key = Column(Text, nullable=False, index=True)
    display_form = Column(Text, nullable=False)
    gloss_en = Column(Text, nullable=True)
    pos = Column(String(20), nullable=True)
    score = Column(Float, nullable=False, default=0.0)
    camel_rank = Column(Integer, nullable=True)
    camel_count = Column(Integer, nullable=True)
    buckwalter_rank = Column(Integer, nullable=True)
    artenten_rank = Column(Integer, nullable=True)
    kelly_rank = Column(Integer, nullable=True)
    kelly_cefr = Column(String(2), nullable=True)
    hindawi_rank = Column(Integer, nullable=True)
    news_rank = Column(Integer, nullable=True)
    islamic_rank = Column(Integer, nullable=True)
    broad_source_count = Column(Integer, nullable=False, default=0)
    confidence_tier = Column(String(20), nullable=False, default="low")
    gap_status = Column(String(30), nullable=True)
    source_flags_json = Column(JSON, nullable=True)
    excluded_reason = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    lemma = relationship("Lemma", foreign_keys=[lemma_id])


class BookFrequencyEntry(Base):
    """One word in the book-text frequency list (see scripts/build_book_frequency.py).

    Ranked by running-text count in real books, independently of what the
    learner already has: ``lemma_id`` is NULL for a word Alif has no lemma for.
    """
    __tablename__ = "book_frequency_entries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    rank = Column(Integer, unique=True, nullable=False, index=True)
    lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=True, index=True)
    lemma_key = Column(Text, nullable=False, index=True)
    pos = Column(String(20), nullable=True)
    count = Column(Integer, nullable=False, default=0)
    version = Column(String(40), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class MaterialJob(Base):
    __tablename__ = "material_jobs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    kind = Column(String(40), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="queued", index=True)
    priority = Column(Integer, nullable=False, default=100, index=True)
    dedupe_key = Column(String(200), nullable=True, index=True)
    payload_json = Column(JSON, nullable=False, default=dict)
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    not_before = Column(DateTime, nullable=True, index=True)
    lease_owner = Column(String(100), nullable=True)
    lease_until = Column(DateTime, nullable=True, index=True)
    last_error = Column(Text, nullable=True)
    result_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    completed_at = Column(DateTime, nullable=True)


class ReviewLog(Base):
    __tablename__ = "review_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=False, index=True)
    rating = Column(Integer, nullable=False)  # 1-4
    reviewed_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    response_ms = Column(Integer)
    context = Column(Text)
    session_id = Column(String(50), index=True)
    fsrs_log_json = Column(JSON)
    review_mode = Column(String(20), default="reading")  # reading/listening
    comprehension_signal = Column(String(20), nullable=True)  # understood/partial/no_idea
    sentence_id = Column(Integer, ForeignKey("sentences.id"), nullable=True)
    credit_type = Column(String(20), nullable=True)  # primary/collateral
    client_review_id = Column(String(50), nullable=True, unique=True)
    is_acquisition = Column(Boolean, default=False, server_default="0")
    was_confused = Column(Boolean, default=False, server_default="0")

    lemma = relationship("Lemma", back_populates="reviews")


class WordReviewEvidence(Base):
    """Immutable token/presentation evidence attached to a sentence review.

    Scheduling remains canonical-lemma based.  This table preserves the exact
    token and rendering condition so morphology/tashkeel effects can be
    analysed without pretending they are independent SRS cards.
    """

    __tablename__ = "word_review_evidence"
    __table_args__ = (
        UniqueConstraint(
            "client_review_id",
            "sentence_word_id",
            name="uq_word_review_evidence_client_token",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    client_review_id = Column(String(50), nullable=False, index=True)
    review_log_id = Column(
        Integer,
        ForeignKey("review_log.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    sentence_word_id = Column(
        Integer,
        ForeignKey("sentence_words.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sentence_id = Column(
        Integer,
        ForeignKey("sentences.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    position = Column(Integer, nullable=False)
    lemma_id = Column(
        Integer,
        ForeignKey("lemmas.lemma_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    canonical_lemma_id = Column(
        Integer,
        ForeignKey("lemmas.lemma_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rating = Column(Integer, nullable=False)
    review_mode = Column(String(20), nullable=False, default="reading")
    protocol_version = Column(Integer, nullable=False)
    is_schedulable_content = Column(
        Boolean, nullable=False, default=True, server_default="1"
    )
    is_function_word = Column(
        Boolean, nullable=False, default=False, server_default="0"
    )
    is_proper_name = Column(
        Boolean, nullable=False, default=False, server_default="0"
    )
    rating_source = Column(
        String(30), nullable=False, default="sentence_comprehension",
        server_default="sentence_comprehension",
    )

    surface_form = Column(Text, nullable=False)
    rendered_front_form = Column(Text, nullable=False)
    default_show_tashkeel = Column(Boolean, nullable=False)
    front_initial_tashkeel_visible = Column(Boolean, nullable=False)
    front_ever_tashkeel_visible = Column(Boolean, nullable=False)
    front_tashkeel_visible_at_answer = Column(Boolean, nullable=False)
    front_toggle_count = Column(Integer, nullable=False, default=0)
    answer_revealed = Column(Boolean, nullable=False, default=False)
    back_tashkeel_visible_at_rating = Column(Boolean, nullable=True)
    back_toggle_count = Column(Integer, nullable=False, default=0)
    failure_causes_json = Column(JSON, nullable=True)
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )


class Sentence(Base):
    __tablename__ = "sentences"

    id = Column(Integer, primary_key=True, autoincrement=True)
    arabic_text = Column(Text, nullable=False)
    english_translation = Column(Text)
    transliteration = Column(Text)
    source = Column(String(20))  # llm/tatoeba/manual/book/corpus/claude_code
    story_id = Column(Integer, ForeignKey("stories.id"), nullable=True, index=True)
    difficulty_score = Column(Float)
    audio_url = Column(Text)
    target_lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=True, index=True)

    times_shown = Column(Integer, default=0)
    max_word_count = Column(Integer, nullable=True)
    last_reading_shown_at = Column(DateTime, nullable=True)
    last_reading_comprehension = Column(String(20), nullable=True)
    last_listening_shown_at = Column(DateTime, nullable=True)
    last_listening_comprehension = Column(String(20), nullable=True)
    is_active = Column(Boolean, default=True, server_default="1")
    created_at = Column(DateTime, nullable=True)
    page_number = Column(Integer, nullable=True)
    mappings_verified_at = Column(DateTime, nullable=True)
    quality_reviewed_at = Column(DateTime, nullable=True)
    quality_natural = Column(Boolean, nullable=True)
    quality_translation_correct = Column(Boolean, nullable=True)
    quality_reason = Column(Text, nullable=True)
    root_focus_id = Column(Integer, ForeignKey("roots.root_id"), nullable=True, index=True)
    kind = Column(String(30), nullable=True, index=True)

    story = relationship("Story", foreign_keys=[story_id])
    root_focus = relationship("Root", foreign_keys=[root_focus_id])
    words = relationship("SentenceWord", back_populates="sentence")
    review_logs = relationship("SentenceReviewLog", back_populates="sentence")
    grammar_features = relationship("SentenceGrammarFeature", back_populates="sentence")


class SentenceWord(Base):
    __tablename__ = "sentence_words"

    id = Column(Integer, primary_key=True, autoincrement=True)
    sentence_id = Column(Integer, ForeignKey("sentences.id"), nullable=False, index=True)
    position = Column(Integer, nullable=False)
    surface_form = Column(Text, nullable=False)
    lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=True)
    is_target_word = Column(Boolean, default=False)
    grammar_role_json = Column(JSON, nullable=True)

    sentence = relationship("Sentence", back_populates="words")


class SentenceReviewLog(Base):
    __tablename__ = "sentence_review_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    sentence_id = Column(Integer, ForeignKey("sentences.id"), nullable=False)
    session_id = Column(String(50), nullable=True, index=True)
    reviewed_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    comprehension = Column(String(20), nullable=False)  # understood/partial/no_idea
    response_ms = Column(Integer, nullable=True)
    reading_timing_json = Column(JSON, nullable=True)
    review_mode = Column(String(20), default="reading")
    client_review_id = Column(String(50), nullable=True, unique=True)

    sentence = relationship("Sentence", back_populates="review_logs")


class ConfusionCapture(Base):
    __tablename__ = "confusion_captures"

    id = Column(Integer, primary_key=True, autoincrement=True)
    failed_lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=False, index=True)
    sentence_id = Column(Integer, ForeignKey("sentences.id"), nullable=True, index=True)
    session_id = Column(String(50), nullable=True, index=True)
    # Product semantics: 1=missed, 2=recognized only after reveal, 3/4=unaided
    # recall. FSRS policy may translate the stored rating before scheduling.
    rating = Column(Integer, nullable=False)
    captured_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)

    # Exactly one of these two is populated, governed by capture_method
    capture_method = Column(String(20), nullable=False)  # 'suggested_pick' | 'free_text'
    confused_with_lemma_id = Column(
        Integer, ForeignKey("lemmas.lemma_id"), nullable=True, index=True
    )
    confused_with_text = Column(Text, nullable=True)

    # Forensics: which candidates the algorithm offered when this was captured.
    # Lets us later answer "did the algorithm ever guess right?"
    candidates_shown_json = Column(JSON, nullable=True)

    # Filled later by Claude-driven analysis batches; null until then
    resolved_lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=True)
    resolution_method = Column(String(20), nullable=True)  # 'llm' | 'manual'
    resolution_confidence = Column(Float, nullable=True)
    resolved_at = Column(DateTime, nullable=True)

    failed_lemma = relationship("Lemma", foreign_keys=[failed_lemma_id])
    confused_with_lemma = relationship("Lemma", foreign_keys=[confused_with_lemma_id])
    resolved_lemma = relationship("Lemma", foreign_keys=[resolved_lemma_id])


class GrammarFeature(Base):
    __tablename__ = "grammar_features"

    feature_id = Column(Integer, primary_key=True, autoincrement=True)
    category = Column(String(30), nullable=False)
    feature_key = Column(String(50), unique=True, nullable=False)
    label_en = Column(Text, nullable=False)
    label_ar = Column(Text)
    sort_order = Column(Integer, default=0)
    form_change_type = Column(String(20), nullable=True)  # form_changing / structural

    sentence_features = relationship("SentenceGrammarFeature", back_populates="feature")
    exposures = relationship("UserGrammarExposure", back_populates="feature")


class SentenceGrammarFeature(Base):
    __tablename__ = "sentence_grammar_features"

    id = Column(Integer, primary_key=True, autoincrement=True)
    sentence_id = Column(Integer, ForeignKey("sentences.id"), nullable=False)
    feature_id = Column(Integer, ForeignKey("grammar_features.feature_id"), nullable=False)
    is_primary = Column(Boolean, default=False)
    source = Column(String(20))  # llm/rule/manual

    sentence = relationship("Sentence", back_populates="grammar_features")
    feature = relationship("GrammarFeature", back_populates="sentence_features")


class UserGrammarExposure(Base):
    __tablename__ = "user_grammar_exposure"

    id = Column(Integer, primary_key=True, autoincrement=True)
    feature_id = Column(Integer, ForeignKey("grammar_features.feature_id"), unique=True, nullable=False)
    times_seen = Column(Integer, default=0)
    times_correct = Column(Integer, default=0)
    first_seen_at = Column(DateTime, nullable=True)
    last_seen_at = Column(DateTime, nullable=True)
    comfort_score = Column(Float, default=0.0)
    introduced_at = Column(DateTime, nullable=True)
    times_confused = Column(Integer, default=0)

    feature = relationship("GrammarFeature", back_populates="exposures")


class Story(Base):
    __tablename__ = "stories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title_ar = Column(Text, nullable=True)
    title_en = Column(Text, nullable=True)
    body_ar = Column(Text, nullable=False)
    body_en = Column(Text, nullable=True)
    transliteration = Column(Text, nullable=True)
    source = Column(String(20), nullable=False)  # generated/imported/book_ocr
    status = Column(String(20), default="active", index=True)  # active/completed/too_difficult/skipped/suspended/generating/failed
    page_count = Column(Integer, nullable=True)
    total_words = Column(Integer, default=0)
    known_count = Column(Integer, default=0)
    unknown_count = Column(Integer, default=0)
    readiness_pct = Column(Float, default=0.0)
    difficulty_level = Column(String(20), nullable=True)
    format_type = Column(String(30), default="standard")  # standard/long/breakdown/arabic_explanation
    archived_at = Column(DateTime, nullable=True)
    audio_filename = Column(String(100), nullable=True)
    voice_id = Column(String(50), nullable=True)
    metadata_json = Column(JSON, nullable=True)  # format-specific data (breakdown halves, arabic explanations)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    completed_at = Column(DateTime, nullable=True)

    words = relationship("StoryWord", back_populates="story", order_by="StoryWord.position")


class StoryWord(Base):
    __tablename__ = "story_words"

    id = Column(Integer, primary_key=True, autoincrement=True)
    story_id = Column(Integer, ForeignKey("stories.id"), nullable=False, index=True)
    position = Column(Integer, nullable=False)
    surface_form = Column(Text, nullable=False)
    lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=True)
    sentence_index = Column(Integer, default=0)
    gloss_en = Column(Text, nullable=True)
    is_known_at_creation = Column(Boolean, default=False)
    is_function_word = Column(Boolean, default=False)
    name_type = Column(String(20), nullable=True)  # "personal" or "place" for proper nouns
    page_number = Column(Integer, nullable=True)

    story = relationship("Story", back_populates="words")
    lemma = relationship("Lemma", back_populates="story_words")


class PageUpload(Base):
    __tablename__ = "page_uploads"

    id = Column(Integer, primary_key=True, autoincrement=True)
    batch_id = Column(String(50), nullable=False, index=True)
    filename = Column(Text, nullable=True)
    status = Column(String(20), default="pending", index=True)  # pending/processing/completed/failed
    extracted_words_json = Column(JSON, nullable=True)
    new_words = Column(Integer, default=0)
    existing_words = Column(Integer, default=0)
    textbook_page_number = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    completed_at = Column(DateTime, nullable=True)


class SnapPage(Base):
    """A page read with Snap: OCR text, translation, sentence alignment and the
    word suggestions, kept so the reader can reopen it (no photo is stored)."""
    __tablename__ = "snap_pages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    arabic_text = Column(Text, nullable=False)
    translation_en = Column(Text, nullable=False, default="")
    sentences_json = Column(JSON, nullable=True)
    words_json = Column(JSON, nullable=True)
    # Every page word matched and sense-checked in the background after OCR
    # (services/snap_prematch.py), so a tap reads it instead of waiting on a
    # model: {"status": "ready"|"failed", "words": {surface: {word, sense}}, ...}.
    prematch_json = Column(JSON, nullable=True)


class LemmaRemapVerdict(Base):
    """A judged move of stored word links (sentence, story or Quran words with
    this surface) from one lemma to another (services/lemma_remap.py), so each
    move is judged once. Lemma ids are not foreign keys."""
    __tablename__ = "lemma_remap_verdicts"
    __table_args__ = (
        UniqueConstraint("old_lemma_id", "new_lemma_id", "surface_key", name="uq_lemma_remap_verdict"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    old_lemma_id = Column(Integer, nullable=False)
    new_lemma_id = Column(Integer, nullable=False)
    surface_key = Column(Text, nullable=False)
    approved = Column(Boolean, nullable=False)
    reason = Column(Text, nullable=True)
    judged_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    # For a "neither" verdict: the word the judge says it is, and the existing
    # entry it resolved to (NULL when the vocabulary lacks it).
    repair_lemma_ar = Column(Text, nullable=True)
    repair_pos = Column(Text, nullable=True)
    repair_gloss = Column(Text, nullable=True)
    repair_lemma_id = Column(Integer, nullable=True)
    repair_checked_at = Column(DateTime, nullable=True)


class LookupMiss(Base):
    """A reason the learner gave for not recognising a word they study, while
    reading outside review (a Snap tap). ``opens_miss`` rows (words in FSRS
    review) open a missed-word recovery entry like a sentence miss; they never
    touch FSRS or the review log. ``lemma_id`` is canonical and not a foreign key."""
    __tablename__ = "lookup_misses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
    lemma_id = Column(Integer, nullable=False, index=True)
    source = Column(String(20), nullable=False)  # snap
    surface = Column(Text, nullable=True)
    sentence_ar = Column(Text, nullable=True)
    snap_id = Column(Integer, nullable=True)
    causes_json = Column(JSON, nullable=False)
    knowledge_state = Column(String(20), nullable=True)
    opens_miss = Column(Boolean, nullable=False, default=False)


class WordFragment(Base):
    """A two-to-three-word phrase for one word, shown as a same-day retry after a
    miss (`fragment_retest_v1`, services/word_fragments.py). Deliberately not a
    Sentence: it never enters a session and earns no sentence credit.
    ``lemma_id`` is not a foreign key, as with WordAddContext."""
    __tablename__ = "word_fragments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    lemma_id = Column(Integer, nullable=False, index=True)
    arabic_text = Column(Text, nullable=False)
    english_translation = Column(Text, nullable=False)
    transliteration = Column(Text, nullable=True)
    target_surface = Column(Text, nullable=False)
    times_shown = Column(Integer, nullable=False, default=0, server_default="0")
    last_shown_at = Column(DateTime, nullable=True)


class WordRetestAssignment(Base):
    """Arm of the fragment A/B for one miss of one word. One row per
    (lemma_id, missed_at); ``delivered`` is what the learner actually saw."""
    __tablename__ = "word_retest_assignments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    lemma_id = Column(Integer, nullable=False, index=True)
    missed_at = Column(DateTime, nullable=False)
    miss_rating = Column(Integer, nullable=True)
    arm = Column(String(20), nullable=False)        # fragment / word_card
    delivered = Column(String(20), nullable=False)  # fragment / word_card
    fragment_id = Column(Integer, nullable=True)
    protocol = Column(String(40), nullable=False)

    __table_args__ = (
        UniqueConstraint("lemma_id", "missed_at", name="uq_word_retest_assignment_miss"),
    )


class WordAddContext(Base):
    """Where a word was added from: the printed surface and its sentence, kept so
    the entry can be checked against real use later (services/add_context.py).
    One row per add. ``lemma_id`` is deliberately not a foreign key, so lemma
    merge and deletion scripts need no change; readers resolve the canonical."""
    __tablename__ = "word_add_contexts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    lemma_id = Column(Integer, nullable=False, index=True)
    source = Column(String(20), nullable=False)  # snap / preread / ...
    surface = Column(Text, nullable=True)
    sentence_ar = Column(Text, nullable=False)
    snap_id = Column(Integer, nullable=True)
    preread_set_id = Column(Integer, nullable=True)
    # A set phrase that gave the sentence its meaning ({"ar", "en"}); offered to
    # the word card as an attested phrase, never stored as the gloss.
    phrase_json = Column(JSON, nullable=True)
    gloss_at_add = Column(Text, nullable=True)
    # fits / broader / different / name, or NULL until checked
    check_verdict = Column(String(20), nullable=True)
    check_json = Column(JSON, nullable=True)
    checked_at = Column(DateTime, nullable=True)
    # True when this add started acquisition for the word (it was not studied before)
    introduced_by_add = Column(Boolean, nullable=True)
    # For a ``different`` verdict: swapped / kept, set when the learner decides
    resolution = Column(String(20), nullable=True)
    resolved_at = Column(DateTime, nullable=True)


class PrereadSet(Base):
    """A batch of upcoming book pages prepared before reading: the page photos
    are read into SnapPages, then the automatic word plan is applied (see
    services/preread_service.py). ``pages_json`` lists
    {page, image, snap_id, error}; ``result_json`` holds the plan and outcome."""
    __tablename__ = "preread_sets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    # uploading -> reading -> analyzing -> applying -> done | failed
    status = Column(String(20), nullable=False, default="uploading")
    pages_json = Column(JSON, nullable=True)
    result_json = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    finished_at = Column(DateTime, nullable=True)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(String(50), nullable=False, index=True)
    screen = Column(String(50), nullable=True)
    role = Column(String(20), nullable=False)  # user/assistant
    content = Column(Text, nullable=False)
    context_summary = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class ContentFlag(Base):
    __tablename__ = "content_flags"

    id = Column(Integer, primary_key=True, autoincrement=True)
    content_type = Column(String(30), nullable=False, index=True)  # word_gloss, sentence_arabic, sentence_english, sentence_transliteration
    lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=True)
    sentence_id = Column(Integer, ForeignKey("sentences.id"), nullable=True)
    status = Column(String(20), default="pending", index=True)  # pending/reviewing/fixed/dismissed
    original_value = Column(Text, nullable=True)
    corrected_value = Column(Text, nullable=True)
    resolution_note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    resolved_at = Column(DateTime, nullable=True)

    lemma = relationship("Lemma")
    sentence = relationship("Sentence")


class ReadingPilotEvent(Base):
    __tablename__ = "reading_pilot_events"

    client_event_id = Column(String(100), primary_key=True)
    payload_json = Column(JSON, nullable=False)
    received_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))


class ActivityLog(Base):
    __tablename__ = "activity_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_type = Column(String(50), nullable=False, index=True)  # flag_resolved, sentences_generated, backfill_completed, etc.
    summary = Column(Text, nullable=False)
    detail_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class VariantDecision(Base):
    __tablename__ = "variant_decisions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    word_bare = Column(Text, nullable=False, index=True)
    base_bare = Column(Text, nullable=False, index=True)
    is_variant = Column(Boolean, nullable=False)
    reason = Column(Text, nullable=True)
    decided_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class PatternInfo(Base):
    __tablename__ = "pattern_info"

    wazn = Column(String(30), primary_key=True)
    wazn_meaning = Column(Text)
    enrichment_json = Column(JSON, nullable=True)


class PipelineSnapshot(Base):
    __tablename__ = "pipeline_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String(10), unique=True, nullable=False)  # YYYY-MM-DD
    box_1_count = Column(Integer, nullable=False, default=0)
    box_2_count = Column(Integer, nullable=False, default=0)
    box_3_count = Column(Integer, nullable=False, default=0)


class LearnerSettings(Base):
    __tablename__ = "learner_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    active_topic = Column(String(30), nullable=True)
    topic_started_at = Column(DateTime, nullable=True)
    words_introduced_in_topic = Column(Integer, default=0)
    topic_history_json = Column(JSON, nullable=True)
    tashkeel_mode = Column(String(10), default="always", server_default="always")  # always/fade/never
    tashkeel_stability_threshold = Column(Float, default=30.0, server_default="30.0")  # days


class QuranicVerse(Base):
    __tablename__ = "quranic_verses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    surah = Column(Integer, nullable=False, index=True)
    ayah = Column(Integer, nullable=False)
    surah_name_ar = Column(Text, nullable=True)
    surah_name_en = Column(Text, nullable=True)
    arabic_text = Column(Text, nullable=False)
    english_translation = Column(Text, nullable=False)
    transliteration = Column(Text, nullable=True)

    # Simple SRS state (not FSRS)
    next_due = Column(DateTime, nullable=True, index=True)  # NULL = unseen
    srs_level = Column(Integer, default=0)  # 0=unseen, 1-7=learning, 8=graduated
    last_rating = Column(String(20), nullable=True)
    last_reviewed = Column(DateTime, nullable=True)
    times_reviewed = Column(Integer, default=0)
    introduced_at = Column(DateTime, nullable=True)

    # Lemmatization tracking
    lemmatized_at = Column(DateTime, nullable=True)

    words = relationship("QuranicVerseWord", back_populates="verse", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("surah", "ayah", name="uq_surah_ayah"),
    )


class QuranicVerseWord(Base):
    __tablename__ = "quranic_verse_words"

    id = Column(Integer, primary_key=True, autoincrement=True)
    verse_id = Column(Integer, ForeignKey("quranic_verses.id"), nullable=False, index=True)
    position = Column(Integer, nullable=False)
    surface_form = Column(Text, nullable=False)
    lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=True)
    is_function_word = Column(Boolean, default=False)

    verse = relationship("QuranicVerse", back_populates="words")
    lemma = relationship("Lemma")


class ConfusionPair(Base):
    __tablename__ = "confusion_pairs"
    __table_args__ = (UniqueConstraint("lemma_a_id", "lemma_b_id", name="uq_confusion_pair_members"),)
    id = Column(Integer, primary_key=True)
    lemma_a_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=False, index=True)
    lemma_b_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=False, index=True)
    lesson_json = Column(JSON, nullable=True)
    generation_state = Column(String(20), nullable=False, default="pending")
    generation_started_at = Column(DateTime, nullable=True)
    generation_error = Column(Text, nullable=True)


class ConfusionLink(Base):
    __tablename__ = "confusion_links"
    capture_id = Column(Integer, ForeignKey("confusion_captures.id", ondelete="CASCADE"), primary_key=True)
    pair_id = Column(Integer, ForeignKey("confusion_pairs.id"), nullable=True, index=True)
    state = Column(String(20), nullable=False)  # linked / needs_confirmation / not_a_word
    candidates_json = Column(JSON, nullable=True)
    resolution_method = Column(String(20), nullable=True)
    resolved_at = Column(DateTime, nullable=True)


class ConfusionAttempt(Base):
    __tablename__ = "confusion_attempts"
    id = Column(Integer, primary_key=True)
    client_attempt_id = Column(String(80), nullable=False, unique=True)
    pair_id = Column(Integer, ForeignKey("confusion_pairs.id"), nullable=False, index=True)
    session_id = Column(String(80), nullable=False)
    question_index = Column(Integer, nullable=False)
    chosen_lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=True)
    target_lemma_id = Column(Integer, ForeignKey("lemmas.lemma_id"), nullable=False)
    correct = Column(Boolean, nullable=False)
    assisted = Column(Boolean, nullable=False, default=False)
    # A wrong answer the learner says came from misreading the sentence, not from mixing
    # up the words: it neither resets nor advances the pair.
    misread = Column(Boolean, nullable=False, default=False, server_default="0")
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)


class GrammarCheckItem(Base):
    """One Arabic word or sentence with four translations that differ in a grammar point.

    Its own table: answers are evidence about a grammar category, never about a lemma.
    The lane does not touch lemmas, FSRS or acquisition (see `grammar_checks.py`).
    `arabic_text` is fully vowelled; `display_text`, when set, is what the learner sees
    (bare text plus only the mark that decides the answer); otherwise the marks are stripped.
    """
    __tablename__ = "grammar_check_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    category = Column(String(30), nullable=False, index=True)
    kind = Column(String(10), nullable=False, default="sentence", server_default="sentence")
    arabic_text = Column(Text, nullable=False, unique=True)
    display_text = Column(Text, nullable=True)
    options_json = Column(JSON, nullable=False)
    answer_index = Column(Integer, nullable=False)
    note = Column(Text, nullable=True)  # lines separated by "\n"
    contrasts_json = Column(JSON, nullable=True)  # per option: the Arabic that would say it (null for the answer)
    words_json = Column(JSON, nullable=True)
    batch = Column(String(40), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    retired_at = Column(DateTime, nullable=True)


class GrammarCheckAnswer(Base):
    __tablename__ = "grammar_check_answers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    item_id = Column(Integer, ForeignKey("grammar_check_items.id"), nullable=False, index=True)
    client_answer_id = Column(String(64), nullable=True, unique=True)
    answered_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    chosen_index = Column(Integer, nullable=False)
    is_correct = Column(Boolean, nullable=False)
    tashkeel_shown = Column(Boolean, nullable=False, default=False, server_default="0")
    response_ms = Column(Integer, nullable=True)
