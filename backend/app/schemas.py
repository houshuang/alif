from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


class RootOut(BaseModel):
    root_id: int
    root: str
    core_meaning_en: Optional[str] = None
    model_config = {"from_attributes": True}


class LemmaOut(BaseModel):
    lemma_id: int
    lemma_ar: str
    lemma_ar_bare: str
    root_id: Optional[int] = None
    pos: Optional[str] = None
    gloss_en: Optional[str] = None
    frequency_rank: Optional[int] = None
    cefr_level: Optional[str] = None
    source: Optional[str] = None
    transliteration_ala_lc: Optional[str] = None
    audio_url: Optional[str] = None
    model_config = {"from_attributes": True}


class LemmaDetailOut(LemmaOut):
    root: Optional[RootOut] = None
    knowledge_state: Optional[str] = None
    model_config = {"from_attributes": True}


class KnowledgeOut(BaseModel):
    id: int
    lemma_id: int
    knowledge_state: str
    last_reviewed: Optional[datetime] = None
    times_seen: int
    times_correct: int
    source: str
    model_config = {"from_attributes": True}


class AnalyzeWordIn(BaseModel):
    word: str


class AnalyzeWordOut(BaseModel):
    word: str
    lemma: Optional[str] = None
    root: Optional[str] = None
    pos: Optional[str] = None
    gloss_en: Optional[str] = None
    source: str = "mock"


class AnalyzeSentenceIn(BaseModel):
    sentence: str


class AnalyzeSentenceOut(BaseModel):
    sentence: str
    words: list[AnalyzeWordOut]
    source: str = "mock"


class StatsOut(BaseModel):
    total_words: int
    known: int
    learning: int
    new: int
    due_today: int
    fsrs_due: int = 0
    acquisition_due: int = 0
    fsrs_reviewed_today: int = 0
    reviews_today: int
    total_reviews: int = 0
    lapsed: int = 0
    acquiring: int = 0
    encountered: int = 0


class DailyStatsPoint(BaseModel):
    date: str
    reviews: int
    words_learned: int
    cumulative_known: int
    accuracy: Optional[float] = None
    # Max total_due_words across the day's session_start events (start-of-day
    # backlog peak); None when no session was logged that day.
    due_backlog: Optional[int] = None


class LearningPaceOut(BaseModel):
    words_per_day_7d: float
    words_per_day_30d: float
    reviews_per_day_7d: float
    reviews_per_day_30d: float
    total_study_days: int
    current_streak: int
    longest_streak: int
    accuracy_7d: Optional[float] = None
    study_days_7d: int = 0


class CEFREstimate(BaseModel):
    level: str
    sublevel: str
    known_words: int
    acquiring_known: int = 0
    next_level: Optional[str] = None
    words_to_next: Optional[int] = None
    reading_coverage_pct: float
    days_to_next_weekly_pace: Optional[int] = None
    days_to_next_today_pace: Optional[int] = None


class GraduatedWord(BaseModel):
    lemma_id: int
    lemma_ar: str
    gloss_en: str | None
    source: str | None = None
    transliteration: str | None = None
    started_at: str | None = None


class IntroducedBySource(BaseModel):
    source: str
    count: int


class IntroducedWordDetail(BaseModel):
    lemma_id: int
    lemma_ar: str
    gloss_en: str | None
    source: str
    transliteration: str | None = None


class TextbookBenchmark(BaseModel):
    name: str
    total_words: int
    known_count: int
    coverage_pct: float
    description: str = ""


class QuranProgress(BaseModel):
    verses_studied: int
    verses_graduated: int
    total_verses: int
    current_surah: str = ""
    current_ayah: int = 0
    unique_words_in_studied: int = 0
    known_word_count: int = 0
    word_coverage_pct: float = 0.0


class ProgressBenchmarks(BaseModel):
    total_words: int
    total_roots: int
    textbooks: list[TextbookBenchmark] = []
    quran: Optional[QuranProgress] = None


class FrequencyCoreBand(BaseModel):
    top_n: int
    learned_count: int
    pipeline_count: int
    total_count: int
    coverage_pct: float
    introduced_count: int = 0
    not_introduced_count: int = 0
    high_confidence_count: int = 0
    medium_confidence_count: int = 0
    low_confidence_count: int = 0
    unmapped_count: int = 0
    state_counts: dict[str, int] = {}


class FrequencyCoreGap(BaseModel):
    core_rank: int
    lemma_id: Optional[int] = None
    display_form: str
    gloss_en: Optional[str] = None
    status: str = "missing"
    confidence_tier: str = "low"
    gap_status: Optional[str] = None


class FrequencyCoreProgress(BaseModel):
    total_entries: int = 0
    learned_prefix_count: int = 0
    bands: list[FrequencyCoreBand] = []
    next_gaps: list[FrequencyCoreGap] = []


class DailyGoalOut(BaseModel):
    new_words_target: int = 30
    introduced_today: int = 0
    introduced_remaining: int = 0
    new_words_pct: float = 0.0
    maintenance_done: int = 0
    maintenance_remaining: int = 0
    maintenance_target: int = 0
    maintenance_pct: float = 0.0
    overall_pct: float = 0.0
    is_complete: bool = False
    fsrs_reviewed_today: int = 0
    acquisition_reviewed_today: int = 0
    fsrs_due: int = 0
    acquisition_due: int = 0
    main_maintenance_done: int = 0
    main_maintenance_remaining: int = 0
    main_maintenance_target: int = 0
    slow_lane_done: int = 0
    slow_lane_budget: int = 0
    slow_lane_remaining: int = 0
    # True when the recovery gate has reduced today's new-word budget below the
    # normal daily cap (new_words_target then reflects the effective budget).
    intake_gated: bool = False


class DebtBreakdownOut(BaseModel):
    """Composition + trajectory of the FSRS due stock, for the stats panel.

    The single headline due number hides that most of it is low-urgency mature
    backlog and shows no direction of travel (user feedback 2026-07-25).
    Buckets are exclusive: urgent = lapsed/learning state or stability < 7d;
    mid = stability 7-30d; mature = stability >= 30d.
    """
    fsrs_due_total: int
    urgent: int
    mid: int
    mature: int
    untouched_14d: int  # due words with no review of any kind in 14 days
    trend_7d: Optional[int] = None  # today's backlog peak minus ~7 days ago; negative = paying down


class RecoveryStatusOut(BaseModel):
    active: bool
    box1_actionable: int
    box1_trigger_limit: int
    box1_reintro_load: int
    box1_reintro_admission_limit: int
    box2_due: int
    box2_limit: int
    main_fsrs_due: int
    main_fsrs_limit: int
    intro_budget_today: int
    intros_used_today: int
    reading_cards_today: int
    reading_cards_for_any_intro: int
    reading_cards_for_full_budget: int
    primary_accuracy_today: Optional[float] = None


class BookGapWord(BaseModel):
    lemma_id: Optional[int] = None
    display: str
    gloss_en: Optional[str] = None
    tokens: int
    status: str  # new / encountered-less states / unmapped


class BookSourceCohort(BaseModel):
    source: str
    total: int
    encountered: int = 0
    box_1: int = 0
    box_2: int = 0
    box_3: int = 0
    learning: int = 0
    known: int = 0
    lapsed: int = 0
    suspended: int = 0


class BookCoverageOut(BaseModel):
    title: str
    target_pct: float = 95.0
    total_tokens: int
    covered_tokens: int      # function/inert + known/learning
    in_progress_tokens: int  # acquiring/lapsed/encountered
    gap_tokens: int          # mapped lemma, not yet started
    unmapped_tokens: int     # not in vocabulary
    covered_pct: float
    in_progress_pct: float   # covered + in-progress, cumulative
    top_gaps: list[BookGapWord] = []
    cohort: Optional[BookSourceCohort] = None


class AnalyticsOut(BaseModel):
    stats: StatsOut
    pace: LearningPaceOut
    cefr: CEFREstimate
    daily_history: list[DailyStatsPoint]
    comprehension_today: Optional["ComprehensionBreakdown"] = None
    graduated_today: list[GraduatedWord] = []
    introduced_today: list[IntroducedBySource] = []
    introduced_words_today: list[IntroducedWordDetail] = []
    calibration_signal: str = "not_enough_data"
    total_words_reviewed_7d: int = 0
    total_words_reviewed_alltime: int = 0
    unique_words_recognized_7d: int = 0
    unique_words_recognized_prior_7d: int = 0
    benchmarks: Optional[ProgressBenchmarks] = None
    daily_goal: Optional[DailyGoalOut] = None
    frequency_core: Optional[FrequencyCoreProgress] = None
    quran_core: Optional[FrequencyCoreProgress] = None
    recovery: Optional[RecoveryStatusOut] = None
    debt: Optional[DebtBreakdownOut] = None


class StabilityBucket(BaseModel):
    label: str
    count: int
    min_days: float
    max_days: float | None


class RetentionStats(BaseModel):
    period_days: int
    total_reviews: int
    correct_reviews: int
    retention_pct: float | None


class ColdRecallBand(BaseModel):
    label: str
    min_gap_days: float
    max_gap_days: float | None
    total_reviews: int = 0
    correct_reviews: int = 0
    retention_pct: float | None = None


class ColdRecallBreakdown(BaseModel):
    period_days: int
    population: str = "primary_non_acquisition"
    total_reviews: int = 0
    correct_reviews: int = 0
    retention_pct: float | None = None
    bands: list[ColdRecallBand]


class StateTransitions(BaseModel):
    period: str  # "today" / "7d" / "30d"
    new_to_learning: int = 0
    learning_to_known: int = 0
    known_to_lapsed: int = 0
    lapsed_to_learning: int = 0


class ComprehensionBreakdown(BaseModel):
    period_days: int
    understood: int = 0
    partial: int = 0
    no_idea: int = 0
    total: int = 0


class StrugglingWord(BaseModel):
    lemma_id: int
    lemma_ar: str
    gloss_en: str | None
    times_seen: int
    total_encounters: int


class RootCoverage(BaseModel):
    total_roots: int
    roots_with_known: int
    roots_fully_mastered: int
    top_partial_roots: list[dict]  # [{root, root_meaning, known, total}]


class SessionDetail(BaseModel):
    session_id: str
    reviewed_at: str
    sentence_count: int
    comprehension: dict  # {understood: N, partial: N, no_idea: N}
    avg_response_ms: float | None


class AcquisitionWord(BaseModel):
    lemma_id: int
    lemma_ar: str
    gloss_en: str | None
    acquisition_box: int
    times_seen: int
    times_correct: int


class RecentGraduation(BaseModel):
    lemma_id: int
    lemma_ar: str
    gloss_en: str | None
    graduated_at: str


class AcquisitionPipeline(BaseModel):
    box_1: list[AcquisitionWord]
    box_2: list[AcquisitionWord]
    box_3: list[AcquisitionWord]
    box_1_count: int
    box_2_count: int
    box_3_count: int
    box_1_due: int = 0
    box_2_due: int = 0
    box_3_due: int = 0
    box_1_in_today: int = 0  # arrivals at box 1 today (new + lapses back)
    box_2_in_today: int = 0  # promotions 1->2 today
    box_3_in_today: int = 0  # promotions 2->3 today
    graduated_today: int = 0
    recent_graduations: list[RecentGraduation]
    # [{date, entered, box_1_in, box_2_in, box_3_in, graduated}] last 7 days
    flow_history: list[dict] = []


class InsightsOut(BaseModel):
    avg_encounters_to_graduation: float | None = None
    graduation_rate_pct: float | None = None
    best_weekday: dict | None = None  # {day_name, accuracy_pct, review_count}
    dark_horse_root: dict | None = None  # {root, meaning, known, total}
    unique_sentences_reviewed: int = 0
    total_sentence_reviews: int = 0
    total_review_cards: int = 0
    total_passage_cards: int = 0
    total_arabic_words_read: int = 0
    total_word_reviews: int = 0
    forgetting_forecast: dict = {}  # {skip_1d: N, skip_3d: N, skip_7d: N}
    record_intro_day: dict | None = None  # {date, count}
    record_graduation_day: dict | None = None  # {date, count}


class DeepAnalyticsOut(BaseModel):
    stability_distribution: list[StabilityBucket]
    retention_7d: RetentionStats
    retention_30d: RetentionStats
    primary_cold_recall_30d: ColdRecallBreakdown
    transitions_today: StateTransitions
    transitions_7d: StateTransitions
    transitions_30d: StateTransitions
    comprehension_7d: ComprehensionBreakdown
    comprehension_30d: ComprehensionBreakdown
    struggling_words: list[StrugglingWord]
    root_coverage: RootCoverage
    recent_sessions: list[SessionDetail]
    acquisition_pipeline: Optional[AcquisitionPipeline] = None
    insights: Optional[InsightsOut] = None
    book_coverage: list[BookCoverageOut] = []


class ImportResultOut(BaseModel):
    imported: int
    skipped_names: int
    skipped_phrases: int
    roots_found: int


class SentenceWordMeta(BaseModel):
    sentence_word_id: int | None = None
    sentence_id: int | None = None
    position: int | None = None
    lemma_id: int | None
    canonical_lemma_id: int | None = None
    surface_form: str
    gloss_en: str | None = None
    stability: float | None = None
    is_due: bool = False
    is_function_word: bool = False
    is_proper_name: bool = False
    knowledge_state: str = "new"
    root: str | None = None
    root_meaning: str | None = None
    root_id: int | None = None
    frequency_rank: int | None = None
    cefr_level: str | None = None
    grammar_tags: list[str] = []
    show_tashkeel: bool = True
    transliteration: str | None = None


class PassageSentenceOut(BaseModel):
    sentence_id: int
    arabic_text: str
    english_translation: str = ""
    transliteration: str | None = None
    start_index: int
    end_index: int


class SentenceReviewItem(BaseModel):
    sentence_id: int | None
    sentence_ids: list[int] = []
    card_type: str = "sentence"
    arabic_text: str
    english_translation: str
    transliteration: str | None = None
    audio_url: str | None = None
    primary_lemma_id: int
    primary_lemma_ar: str
    primary_gloss_en: str
    words: list[SentenceWordMeta]
    passage_sentences: list[PassageSentenceOut] = []
    passage_metadata: dict | None = None
    grammar_features: list[str] = []
    selection_info: dict | None = None


class PatternFamilyItem(BaseModel):
    lemma_id: int
    lemma_ar: str
    gloss_en: str | None = None
    pos: str | None = None
    knowledge_state: str | None = None


class IntroCandidateOut(BaseModel):
    lemma_id: int
    lemma_ar: str
    gloss_en: str | None = None
    pos: str | None = None
    transliteration: str | None = None
    root: str | None = None
    root_meaning: str | None = None
    root_id: int | None = None
    insert_at: int = 0
    forms_json: dict | None = None
    example_ar: str | None = None
    example_en: str | None = None
    audio_url: str | None = None
    grammar_features: list[str] = []
    grammar_details: list[dict] = []
    root_family: list[dict] = []
    story_title: str | None = None
    wazn: str | None = None
    wazn_meaning: str | None = None


class ReintroCardOut(BaseModel):
    lemma_id: int
    lemma_ar: str
    gloss_en: str | None = None
    pos: str | None = None
    transliteration: str | None = None
    root: str | None = None
    root_meaning: str | None = None
    root_id: int | None = None
    forms_json: dict | None = None
    forms_translit: dict | None = None
    example_ar: str | None = None
    example_en: str | None = None
    audio_url: str | None = None
    grammar_features: list[str] = []
    grammar_details: list[dict] = []
    times_seen: int = 0
    root_family: list[dict] = []
    memory_hooks: dict | None = None
    etymology: dict | None = None
    word_card: dict | None = None
    wazn: str | None = None
    wazn_meaning: str | None = None
    source: str | None = None
    intro_kind: str | None = None
    frequency_rank: int | None = None
    frequency_source_count: int | None = None
    test_sentence_id: int | None = None
    max_test_card_distance: int | None = None


class ReintroResultIn(BaseModel):
    lemma_id: int
    # ``remember`` / ``show_again`` remain accepted so offline queue entries
    # created by older clients drain safely without becoming scored reviews.
    result: Literal["acknowledged", "remember", "show_again"] = "acknowledged"
    session_id: str | None = None
    client_review_id: str | None = None


class VerseWordOut(BaseModel):
    surface_form: str
    lemma_id: int | None = None
    lemma_ar: str | None = None
    gloss_en: str | None = None
    root: str | None = None
    root_meaning: str | None = None
    pos: str | None = None
    is_function_word: bool = False


class VerseCardOut(BaseModel):
    verse_id: int
    surah: int
    ayah: int
    surah_name_ar: str | None = None
    surah_name_en: str | None = None
    arabic_text: str
    english_translation: str
    transliteration: str | None = None
    srs_level: int
    is_new: bool = False
    words: list[VerseWordOut] = []


class VerseReviewIn(BaseModel):
    verse_id: int
    rating: str  # got_it / partially / not_yet
    session_id: str | None = None
    response_ms: int | None = None
    client_review_id: str | None = None


class SentenceSessionOut(BaseModel):
    session_id: str
    items: list[SentenceReviewItem]
    total_due_words: int
    covered_due_words: int
    intro_candidates: list[IntroCandidateOut] = []
    reintro_cards: list[ReintroCardOut] = []
    experiment_intro_cards: list[ReintroCardOut] = []
    grammar_intro_needed: list[str] = []
    grammar_refresher_needed: list[str] = []
    verse_cards: list[VerseCardOut] = []
    selection_diagnostics: dict = {}
    # fragment_followup_v1: phrase cards that replace a sentence card for a
    # missed word's scheduled follow-up (WrapUpCardOut with `fragment` set).
    followup_fragment_cards: list[dict] = []


class ConfusionCaptureIn(BaseModel):
    failed_lemma_id: int
    capture_method: str  # 'suggested_pick' | 'free_text'
    confused_with_lemma_id: int | None = None
    confused_with_text: str | None = None
    candidates_shown: list[int] = []


WordFailureCause = Literal[
    "retrieval_lapse",
    "mixed_up",
    "unfamiliar_form",
    "missing_tashkeel",
]


class WordReviewEvidenceIn(BaseModel):
    sentence_word_id: int
    rating: Literal[1, 2, 3]
    surface_form: str
    rendered_front_form: str
    default_show_tashkeel: bool
    front_initial_tashkeel_visible: bool
    front_ever_tashkeel_visible: bool
    front_tashkeel_visible_at_answer: bool
    front_toggle_count: int = 0
    answer_revealed: bool = False
    back_tashkeel_visible_at_rating: bool | None = None
    back_toggle_count: int = 0
    failure_causes: list[WordFailureCause] = Field(default_factory=list)


class ReadingTimingIn(BaseModel):
    version: Literal[1]
    elapsed_ms: int | None = Field(default=None, ge=0, le=86_400_000, strict=True)
    exclusions: list[Literal[
        "manual", "background", "navigation", "clock_gap", "clock_error",
        "assistance", "marked_word", "not_started", "audio_first", "audio_only",
    ]] = Field(default_factory=list, max_length=10)


class SentenceReviewSubmitIn(BaseModel):
    sentence_id: int | None = None
    sentence_ids: list[int] = []
    primary_lemma_id: int
    comprehension_signal: str  # understood/partial/no_idea
    missed_lemma_ids: list[int] = []
    confused_lemma_ids: list[int] = []
    confusion_candidate_lemma_ids: dict[int, list[int]] = {}
    confusion_captures: list[ConfusionCaptureIn] = []
    response_ms: int | None = None
    reading_timing: ReadingTimingIn | None = None
    session_id: str | None = None
    review_mode: str = "reading"
    client_review_id: str | None = None
    audio_play_count: int | None = None
    lookup_count: int | None = None
    fragment_id: int | None = None  # phrase shown on a follow-up card (review_mode="fragment")
    parent_card_type: str | None = None  # passage|sentence|wrapup|... — set by frontend so analytics can split passage-internal reviews
    rating2_prompt_shown_sentence_word_ids: list[int] = Field(
        default_factory=list
    )
    failure_cause_prompt_shown_sentence_word_ids: list[int] = Field(
        default_factory=list
    )
    word_evidence_protocol_version: int | None = None
    word_review_evidence: list[WordReviewEvidenceIn] = Field(default_factory=list)

    @field_validator("word_review_evidence", mode="before")
    @classmethod
    def drop_malformed_word_evidence(cls, value):
        """Diagnostic telemetry must never invalidate the scheduling review."""
        if not isinstance(value, list):
            return []
        valid: list[WordReviewEvidenceIn] = []
        for row in value:
            try:
                valid.append(WordReviewEvidenceIn.model_validate(row))
            except (TypeError, ValueError):
                continue
        return valid


class SentenceReviewSubmitOut(BaseModel):
    word_results: list[dict]
    word_evidence_saved: int = 0


class WordJourneyItem(BaseModel):
    lemma_id: int
    lemma_ar: str
    gloss_en: str | None
    old_state: str
    new_state: str
    graduated: bool = False
    old_box: int | None = None
    new_box: int | None = None


class SessionSummaryOut(BaseModel):
    word_journeys: list[WordJourneyItem]
    sentence_count: int
    sentences_understood: int = 0
    sentences_partial: int = 0
    sentences_no_idea: int = 0
    avg_response_ms: float | None = None
    review_card_count: int = 0
    passage_card_count: int = 0
    arabic_word_count: int = 0
    word_review_count: int = 0
    word_red_count: int = 0
    word_yellow_count: int = 0
    word_green_count: int = 0


class PartialRootOut(BaseModel):
    root: str
    root_meaning: str | None
    known: int
    total: int


class SessionEndOut(BaseModel):
    word_journeys: list[WordJourneyItem]
    sentence_count: int
    sentences_understood: int = 0
    sentences_partial: int = 0
    sentences_no_idea: int = 0
    avg_response_ms: float | None = None
    review_card_count: int = 0
    passage_card_count: int = 0
    arabic_word_count: int = 0
    word_review_count: int = 0
    word_red_count: int = 0
    word_yellow_count: int = 0
    word_green_count: int = 0
    known_count: int = 0
    reviews_today: int = 0
    fsrs_reviewed_today: int = 0
    fsrs_due: int = 0
    acquisition_due: int = 0
    retention_7d_pct: float | None = None
    graduated_today_count: int = 0
    pipeline_box_1: int = 0
    pipeline_box_2: int = 0
    pipeline_box_3: int = 0
    historical_avg_response_ms: float | None = None
    top_partial_roots: list[PartialRootOut] = []
    graduated_today: list[GraduatedWord] = []
    introduced_words_today: list[IntroducedWordDetail] = []
    daily_goal: Optional[DailyGoalOut] = None


class SprintProgressOut(BaseModel):
    net_today: int | None = None
    net_week: int | None = None
    today: int
    daily_goal: int
    week: int
    weekly_goal: int
    known: int
    goal: int
    starting_known: int
    pace_known: int
    deadline: str
    needed_per_day: float


class TodayProgressOut(BaseModel):
    cards: int
    due_words: int
    words_reviewed: int
    words_correct: int
    new_words: int
    moved_up: int
    graduated: int
    known: int


class BulkSyncItem(BaseModel):
    type: str  # "sentence"
    payload: dict
    client_review_id: str


class BulkSyncIn(BaseModel):
    reviews: list[BulkSyncItem]


class BulkSyncItemResult(BaseModel):
    client_review_id: str
    status: str  # "ok" | "duplicate" | "error"
    error: str | None = None


class BulkSyncOut(BaseModel):
    results: list[BulkSyncItemResult]


# --- Wrap-up and Recap schemas ---

class WrapUpIn(BaseModel):
    seen_lemma_ids: list[int]
    missed_lemma_ids: list[int] = []
    session_id: str | None = None
    # True for the same-day retry of one missed word: the server assigns the
    # fragment_retest_v1 arm and may attach a fragment to the card.
    checkpoint: bool = False


class WrapUpCardOut(BaseModel):
    lemma_id: int
    lemma_ar: str
    lemma_ar_bare: str
    gloss_en: str | None = None
    transliteration: str | None = None
    pos: str | None = None
    forms_json: dict | list | None = None
    root: str | None = None
    root_meaning: str | None = None
    root_id: int | None = None
    etymology_json: dict | None = None
    memory_hooks_json: dict | None = None
    is_acquiring: bool = False
    wazn: str | None = None
    wazn_meaning: str | None = None
    forms_translit: dict | None = None
    pattern_examples: list[dict] = []
    root_family: list[dict] = []
    retest_arm: str | None = None
    fragment: dict | None = None
    # The word's open miss already includes a missed word card: show more support.
    extra_support: bool = False


class WrapUpOut(BaseModel):
    cards: list[WrapUpCardOut]


class RecapIn(BaseModel):
    last_session_lemma_ids: list[int]


# --- Story schemas ---

class StoryWordMetaOut(BaseModel):
    position: int
    surface_form: str
    lemma_id: int | None = None
    gloss_en: str | None = None
    is_known: bool = False
    is_function_word: bool = False
    name_type: str | None = None
    sentence_index: int = 0


class PageReadiness(BaseModel):
    page: int
    new_words: int
    learned_words: int
    unlocked: bool


class BookPageWordOut(BaseModel):
    lemma_id: int
    arabic: str
    gloss_en: str | None = None
    transliteration: str | None = None
    knowledge_state: str | None = None
    is_new: bool = False


class BookPageSentenceOut(BaseModel):
    id: int
    arabic_text: str
    english_translation: str | None = None
    seen: bool = False


class BookPageTokenOut(BaseModel):
    position: int
    sentence_index: int | None = None
    surface_form: str
    lemma_id: int | None = None
    lemma_ar: str | None = None
    gloss_en: str | None = None
    knowledge_state: str | None = None
    acquisition_box: int | None = None
    stability: float | None = None
    show_tashkeel: bool = True
    is_function_word: bool = False
    is_proper_name: bool = False
    is_schedulable: bool = False
    has_full_entry: bool = False
    reader_gloss_eligible: bool = False


class BookPassageOut(BaseModel):
    sentence_index: int
    sentence_indices: list[int] = Field(default_factory=list)
    arabic_text: str
    english_translation: str | None = None
    token_positions: list[int] = Field(default_factory=list)


class BookPageDetailOut(BaseModel):
    story_id: int
    page_number: int
    source_page_number: int | None = None
    pdf_page_number: int | None = None
    page_count: int = 1
    story_title_ar: str | None = None
    story_title_en: str | None = None
    english_translation: str | None = None
    completed: bool = False
    looked_up_lemma_ids: list[int] = Field(default_factory=list)
    completed_sentence_indices: list[int] = Field(default_factory=list)
    resume_sentence_index: int | None = None
    resume_token_position: int | None = None
    known_count: int = 0
    new_not_started: int = 0
    new_learning: int = 0
    tokens: list[BookPageTokenOut] = Field(default_factory=list)
    words: list[BookPageWordOut] = Field(default_factory=list)
    sentences: list[BookPageSentenceOut] = Field(default_factory=list)
    passages: list[BookPassageOut] = Field(default_factory=list)


class BookPageCompleteIn(BaseModel):
    reader_policy: Literal["clean", "guided"] = "clean"
    looked_up_lemma_ids: list[int] = Field(default_factory=list)
    sentence_indices: list[int] = Field(default_factory=list)
    passage_token_positions: list[int] = Field(default_factory=list)
    unknown_lemma_ids: list[int] = Field(default_factory=list)
    unknown_token_positions: list[int] = Field(default_factory=list)
    dont_learn_token_positions: list[int] = Field(default_factory=list)
    learn_token_positions: list[int] = Field(default_factory=list)
    reading_time_ms: int | None = None
    client_review_id: str | None = None


class BookPageCompleteOut(BaseModel):
    story_id: int
    page_number: int
    sentence_indices: list[int] = Field(default_factory=list)
    passage_token_positions: list[int] = Field(default_factory=list)
    newly_known: int = 0
    scheduled: int = 0
    box2_floor: int = 0
    reviewed_again: int = 0
    dont_learn: int = 0
    guided_inert: int = 0
    guided_started: int = 0
    skipped: int = 0
    duplicate: bool = False


class ProcessedBookPageIn(BaseModel):
    arabic: str
    english: str | None = None


class ProcessedBookImportIn(BaseModel):
    title_ar: str
    title_en: str | None = None
    author: str | None = None
    pages: list[ProcessedBookPageIn]


class StoryOut(BaseModel):
    id: int
    title_ar: str | None = None
    title_en: str | None = None
    source: str
    status: str
    readiness_pct: float
    unknown_count: int
    total_words: int
    difficulty_level: str | None = None
    format_type: str | None = None
    archived_at: str | None = None
    audio_filename: str | None = None
    page_count: int | None = None
    sentence_count: int | None = None
    sentences_seen: int | None = None
    page_readiness: list[PageReadiness] | None = None
    new_total: int | None = None
    new_learning: int | None = None
    pages_read: int | None = None
    last_read_page: int | None = None
    next_unread_page: int | None = None
    created_at: str
    estimated_days_to_ready: int | None = None
    model_config = {"from_attributes": True}


class StoryDetailOut(BaseModel):
    id: int
    title_ar: str | None = None
    title_en: str | None = None
    body_ar: str
    body_en: str | None = None
    transliteration: str | None = None
    source: str
    status: str
    readiness_pct: float
    unknown_count: int
    total_words: int
    known_count: int
    cold_unknown_count: int = 0
    warm_unknown_count: int = 0
    reading_readiness_pct: float = 0.0
    difficulty_level: str | None = None
    format_type: str | None = None
    archived_at: str | None = None
    audio_filename: str | None = None
    voice_id: str | None = None
    page_count: int | None = None
    sentence_count: int | None = None
    sentences_seen: int | None = None
    page_readiness: list[PageReadiness] | None = None
    completed_at: str | None = None
    created_at: str
    words: list[StoryWordMetaOut]


class PretestWordOut(BaseModel):
    lemma_id: int
    arabic: str
    gloss_en: str
    root_ar: str | None = None
    token_frequency: int


class StoryGenerateIn(BaseModel):
    difficulty: str = "beginner"
    max_sentences: int = 6
    length: str = "medium"  # short/medium/long
    topic: str | None = None
    format_type: str = "standard"  # standard/long/breakdown/arabic_explanation


class StoryGenerateOut(BaseModel):
    id: int
    status: str


class StoryImportIn(BaseModel):
    arabic_text: str
    title: str | None = None


class StoryCompleteIn(BaseModel):
    looked_up_lemma_ids: list[int] = []
    reading_time_ms: int | None = None


class StoryLookupIn(BaseModel):
    lemma_id: int
    position: int


class StoryLookupOut(BaseModel):
    lemma_id: int
    gloss_en: str | None = None
    transliteration: str | None = None
    root: str | None = None
    pos: str | None = None


class StoryReadinessOut(BaseModel):
    readiness_pct: float
    unknown_count: int
    unknown_words: list[dict]


# --- Chat schemas ---

class AskQuestionIn(BaseModel):
    question: str
    context: str = ""
    screen: str = ""
    conversation_id: str | None = None


class AskQuestionOut(BaseModel):
    answer: str
    conversation_id: str


class ChatMessageOut(BaseModel):
    role: str
    content: str
    created_at: datetime
    model_config = {"from_attributes": True}


class ConversationSummary(BaseModel):
    conversation_id: str
    screen: str
    preview: str
    created_at: datetime
    message_count: int


class ConversationDetail(BaseModel):
    conversation_id: str
    screen: str
    context_summary: str | None
    messages: list[ChatMessageOut]


# --- OCR / Textbook Scanner schemas ---

class PageUploadOut(BaseModel):
    id: int
    batch_id: str
    filename: str | None = None
    status: str
    new_words: int
    existing_words: int
    textbook_page_number: int | None = None
    error_message: str | None = None
    created_at: str
    completed_at: str | None = None
    extracted_words: list[dict] = []
    model_config = {"from_attributes": True}


class BatchUploadOut(BaseModel):
    batch_id: str
    pages: list[PageUploadOut]
    total_new: int
    total_existing: int


class OCRStoryImportOut(BaseModel):
    extracted_text: str


# --- Confusion analysis schemas ---

class CliticPart(BaseModel):
    text: str
    label: str
    type: str  # "proclitic" or "enclitic"

class MorphDecomposition(BaseModel):
    prefix_clitics: list[CliticPart] = []
    stem: str
    suffix_clitics: list[CliticPart] = []
    matched_form_key: str | None = None
    matched_form_label: str = "dictionary form"

class SimilarWord(BaseModel):
    lemma_id: int
    lemma_ar: str
    lemma_ar_bare: str
    gloss_en: str | None = None
    pos: str | None = None
    edit_distance: int
    rasm_distance: int
    diff_positions: list[dict] = []
    knowledge_state: str | None = None
    key_forms: dict[str, str] = {}
    match_reason: str | None = None
    matched_form: str | None = None
    matched_form_key: str | None = None
    matched_target: str | None = None
    score: int | None = None

class PhoneticSimilarWord(BaseModel):
    lemma_id: int
    lemma_ar: str
    gloss_en: str | None = None
    phonetic_distance: int
    confused_pairs: list[str] = []
    knowledge_state: str | None = None

class PrefixHint(BaseModel):
    letter: str
    is_prefix: bool
    root_ar: str | None = None
    root_meaning: str | None = None
    hint_text: str

class SurfaceMorphology(BaseModel):
    category: str  # verb_present | verb_other | derived_form | proclitic | enclitic | inflection
    form_key: str | None = None
    explanation: str | None = None


class ConfusionAnalysisOut(BaseModel):
    confusion_type: str | None  # "morphological" | "visual" | "both" | None
    surface_form: str
    lemma_id: int
    lemma_ar: str
    gloss_en: str | None = None
    decomposition: MorphDecomposition | None = None
    morphology: SurfaceMorphology | None = None
    similar_words: list[SimilarWord] = []
    phonetic_similar: list[PhoneticSimilarWord] = []
    prefix_hint: PrefixHint | None = None
    # Which form the sentence shows, e.g. "present · they (m.)"; None when unsure or nothing to say.
    form_description: str | None = None
