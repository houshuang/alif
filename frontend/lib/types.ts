export type ReviewMode = "reading" | "listening" | "quiz" | "fragment";
export type ComprehensionSignal = "understood" | "partial" | "no_idea";
export type WordCategory = "proper_name" | "onomatopoeia";

export interface SelectionInfo {
  reason: string;
  word_reason?: string;
  score?: number | null;
  order?: number | null;
  components?: Record<string, number | boolean> | null;
  due_lemma_ids?: number[];
}

export interface Word {
  id: number;
  arabic: string;
  english: string;
  transliteration: string;
  root: string | null;
  pos: string;
  state: "new" | "learning" | "known" | "lapsed" | "suspended" | "acquiring" | "encountered";
  due_date: string | null;
  times_seen: number;
  times_correct: number;
  last_reviewed: string | null;
  knowledge_score: number;
  frequency_rank: number | null;
  cefr_level: string | null;
  last_ratings?: number[];
  last_review_gaps?: (number | null)[];
}

export interface ReviewHistoryEntry {
  rating: number;
  reviewed_at: string | null;
  response_ms: number | null;
  credit_type: string | null;
  comprehension_signal: string | null;
  review_mode: string | null;
  sentence_arabic?: string;
  sentence_english?: string;
}

export interface GrammarFeatureDetail {
  feature_key: string;
  category: string | null;
  label_en: string;
  label_ar: string | null;
}

export interface WordSentenceStat {
  sentence_id: number;
  surface_forms: string[];
  sentence_arabic: string;
  sentence_english: string | null;
  sentence_transliteration: string | null;
  seen_count: number;
  missed_count: number;
  confused_count: number;
  understood_count: number;
  primary_count: number;
  collateral_count: number;
  accuracy_pct: number | null;
  last_reviewed_at: string | null;
}

export interface SourceInfo {
  type: string;
  story_id?: number;
  story_title?: string;
}

export type AttentionDisposition = "maintain" | "reading_support" | "parked";

export interface WordDetail extends Word {
  attention_disposition?: AttentionDisposition;
  attention_reason?: string | null;
  times_reviewed: number;
  correct_count: number;
  forms_json?: WordForms | null;
  grammar_features: GrammarFeatureDetail[];
  root_family: { id: number; arabic: string; english: string; transliteration?: string | null }[];
  root_id?: number | null;
  pattern_family?: PatternFamilyItem[];
  review_history: ReviewHistoryEntry[];
  sentence_stats: WordSentenceStat[];
  source_info?: SourceInfo | null;
  word_category?: WordCategory | null;
  etymology_json?: EtymologyData | null;
  memory_hooks_json?: MemoryHooksData | null;
  wazn?: string | null;
  wazn_meaning?: string | null;
  forms_translit?: Record<string, string> | null;
  pattern_examples?: PatternExample[];
  acquisition_box?: number | null;
}

export interface Stats {
  total_words: number;
  known_words: number;
  learning_words: number;
  new_words: number;
  due_today: number;
  fsrs_due: number;
  acquisition_due: number;
  fsrs_reviewed_today: number;
  reviews_today: number;
  streak_days: number;
  total_reviews: number;
  lapsed: number;
  acquiring: number;
  encountered: number;
}

export interface DailyStats {
  date: string;
  reviews: number;
  words_learned: number;
  cumulative_known: number;
  accuracy: number | null;
  due_backlog?: number | null;
}

export interface LearningPace {
  words_per_day_7d: number;
  words_per_day_30d: number;
  reviews_per_day_7d: number;
  reviews_per_day_30d: number;
  total_study_days: number;
  current_streak: number;
  longest_streak: number;
  accuracy_7d: number | null;
  study_days_7d: number;
}

export interface CEFREstimate {
  level: string;
  sublevel: string;
  known_words: number;
  acquiring_known: number;
  next_level: string | null;
  words_to_next: number | null;
  reading_coverage_pct: number;
  days_to_next_weekly_pace?: number | null;
  days_to_next_today_pace?: number | null;
}

export interface PatternFamilyItem {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  pos: string | null;
  knowledge_state: string | null;
}

export interface EtymologyData {
  root_meaning: string | null;
  pattern: string | null;
  pattern_meaning: string | null;
  derivation: string | null;
  semantic_field: string | null;
  related_loanwords: string[];
  cultural_note: string | null;
}

export interface MemoryHooksData {
  mnemonic: string | null;
  // ISO date the storage-time quality judge approved this mnemonic. Mnemonics
  // display ONLY when present (see lib/feature-flags.ts showMnemonic).
  approved_at?: string | null;
  approved_by?: string | null;
  cognates: { lang: string; word: string; note: string }[] | null;
  collocations: { ar: string; en: string }[] | null;
  usage_context: string | null;
  fun_fact: string | null;
}

export interface WrapUpCard {
  lemma_id: number;
  lemma_ar: string;
  lemma_ar_bare: string;
  gloss_en: string | null;
  transliteration: string | null;
  pos: string | null;
  forms_json: WordForms | null;
  root: string | null;
  root_meaning: string | null;
  root_id: number | null;
  etymology_json: EtymologyData | null;
  memory_hooks_json?: MemoryHooksData | null;
  wazn?: string | null;
  wazn_meaning?: string | null;
  forms_translit?: Record<string, string> | null;
  pattern_examples?: PatternExample[];
  root_family?: { lemma_id: number; lemma_ar: string; gloss_en: string | null; transliteration?: string | null; state: string }[];
  retest_arm?: "fragment" | "word_card" | "followup_phrase" | null;
  fragment?: {
    id: number;
    arabic: string;
    english: string;
    transliteration: string | null;
    target_surface: string;
    /** Phrase follow-ups only: when the miss this card answers was recorded (ISO, UTC). */
    missed_at?: string;
  } | null;
  extra_support?: boolean;
}

export interface RecapItem {
  sentence_id: number;
  arabic_text: string;
  english_translation: string;
  transliteration: string | null;
  audio_url: string | null;
  primary_lemma_id: number;
  words: SentenceWordMeta[];
  is_recap: boolean;
}

export interface WordForms {
  gender?: string;
  plural?: string;
  present?: string;
  masdar?: string;
  active_participle?: string;
  verb_form?: string;
  feminine?: string;
  elative?: string;
}

export interface PatternExample {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  transliteration: string | null;
  root: string | null;
  root_meaning: string | null;
  knowledge_state: string | null;
}

export interface LearnCandidate {
  lemma_id: number;
  lemma_ar: string;
  lemma_ar_bare: string;
  gloss_en: string;
  pos: string;
  transliteration: string | null;
  frequency_rank: number | null;
  cefr_level: string | null;
  root: string | null;
  root_meaning: string | null;
  root_id: number | null;
  forms_json: WordForms | null;
  audio_url: string | null;
  example_ar: string | null;
  example_en: string | null;
  grammar_features?: string[];
  grammar_details?: GrammarFeatureDetail[];
  word_category?: WordCategory | null;
  wazn?: string | null;
  wazn_meaning?: string | null;
  forms_translit?: Record<string, string> | null;
  pattern_examples?: PatternExample[];
  score: number;
  etymology_json?: EtymologyData | null;
  memory_hooks_json?: MemoryHooksData | null;
  story_title?: string | null;
  root_family?: {
    lemma_id: number;
    lemma_ar: string;
    gloss_en: string | null;
    pos: string | null;
    transliteration: string | null;
    wazn?: string | null;
    wazn_meaning?: string | null;
    state: string;
  }[];
  score_breakdown: {
    frequency: number;
    root_familiarity: number;
    recency_bonus: number;
    story_bonus: number;
    encountered_bonus: number;
    known_siblings: number;
    total_siblings: number;
  };
}

export interface RootFamilyWord {
  lemma_id: number;
  lemma_ar: string;
  lemma_ar_bare: string;
  gloss_en: string;
  pos: string;
  transliteration: string | null;
  wazn?: string | null;
  wazn_meaning?: string | null;
  state: string;
}

export interface IntroduceResult {
  lemma_id: number;
  lemma_ar?: string;
  gloss_en?: string;
  state: string;
  already_known: boolean;
  root?: string | null;
  root_meaning?: string | null;
  root_family?: RootFamilyWord[];
}

export interface SentenceWordMeta {
  sentence_word_id?: number | null;
  sentence_id?: number | null;
  position?: number | null;
  lemma_id: number | null;
  canonical_lemma_id?: number | null;
  surface_form: string;
  gloss_en: string | null;
  stability: number | null;
  is_due: boolean;
  is_function_word: boolean;
  is_proper_name?: boolean;
  knowledge_state: string;
  root: string | null;
  root_meaning: string | null;
  root_id: number | null;
  frequency_rank: number | null;
  cefr_level: string | null;
  grammar_tags?: string[];
  show_tashkeel?: boolean;
  transliteration?: string | null;
}

export interface PassageSentence {
  sentence_id: number;
  arabic_text: string;
  english_translation: string;
  transliteration?: string | null;
  start_index: number;
  end_index: number;
}

export interface PassageExperimentMetadata {
  story_id?: number | null;
  experiment_version?: string | null;
  narrative_mode?: string | null;
  morphology_focus?: boolean | null;
  morphology_target_lemma_id?: number | null;
  target_lemma_ids?: number[];
  target_occurrence_counts?: Record<string, number>;
  target_surface_form_counts?: Record<string, number>;
  target_max_identical_surface_uses?: Record<string, number>;
  running_word_count?: number;
}

/** Lazily written per lemma by backend word_card.py; null until the word has one. */
export interface WordCard {
  version: number;
  /** From the basic word to this one; the last step is this lemma. Empty when there is none. */
  chain: { ar: string; en: string; tag: string; lemma_id: number | null }[];
  /** Short glosses for stored forms, keyed like forms_json (present, masdar, active_participle…). */
  forms: Record<string, string>;
  /** Set phrases containing the word; attested = also counted in the book corpus. */
  phrases: { ar: string; en: string; attested: boolean }[];
  /** Version 2+: two or more clearly different meanings, each with a short example; empty for one meaning. */
  senses?: { en: string; ar: string; example_en: string }[];
  generated_at?: string;
}

export interface WordLookupResult {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  transliteration: string | null;
  root: string | null;
  root_meaning: string | null;
  root_id: number | null;
  pos: string | null;
  forms_json: WordForms | null;
  example_ar: string | null;
  example_en: string | null;
  grammar_details: GrammarFeatureDetail[];
  is_function_word?: boolean;
  frequency_rank: number | null;
  cefr_level: string | null;
  memory_hooks_json?: MemoryHooksData | null;
  etymology_json?: EtymologyData | null;
  word_card?: WordCard | null;
  word_category?: WordCategory | null;
  wazn?: string | null;
  wazn_meaning?: string | null;
  forms_translit?: Record<string, string> | null;
  pattern_examples?: PatternExample[];
  root_family: {
    lemma_id: number;
    lemma_ar: string;
    gloss_en: string | null;
    pos: string | null;
    transliteration: string | null;
    wazn?: string | null;
    wazn_meaning?: string | null;
    state: string;
  }[];
}

export interface SentenceReviewItem {
  card_type?: "sentence" | "passage";
  sentence_id: number | null;
  sentence_ids?: number[];
  passage_sentences?: PassageSentence[];
  passage_metadata?: PassageExperimentMetadata | null;
  arabic_text: string;
  english_translation: string;
  transliteration: string | null;
  audio_url: string | null;
  primary_lemma_id: number;
  primary_lemma_ar: string;
  primary_gloss_en: string;
  words: SentenceWordMeta[];
  grammar_features?: string[];
  selection_info?: SelectionInfo | null;
}

export interface IntroCandidate {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  pos: string | null;
  transliteration: string | null;
  root: string | null;
  root_meaning: string | null;
  root_id: number | null;
  insert_at: number;
  forms_json: WordForms | null;
  example_ar: string | null;
  example_en: string | null;
  audio_url: string | null;
  grammar_features: string[];
  grammar_details: GrammarFeatureDetail[];
  story_title?: string | null;
  wazn?: string | null;
  wazn_meaning?: string | null;
  root_family: {
    lemma_id: number;
    lemma_ar: string;
    gloss_en: string | null;
    pos: string | null;
    transliteration: string | null;
    wazn?: string | null;
    wazn_meaning?: string | null;
    state: string;
  }[];
}

export interface ReintroCard {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  pos: string | null;
  transliteration: string | null;
  root: string | null;
  root_meaning: string | null;
  root_id: number | null;
  forms_json: WordForms | null;
  forms_translit?: Record<string, string> | null;
  example_ar: string | null;
  example_en: string | null;
  audio_url: string | null;
  grammar_features: string[];
  grammar_details: GrammarFeatureDetail[];
  times_seen: number;
  root_family: {
    lemma_id: number;
    lemma_ar: string;
    gloss_en: string | null;
    pos: string | null;
    transliteration: string | null;
    wazn?: string | null;
    wazn_meaning?: string | null;
    state: string;
  }[];
  memory_hooks?: { mnemonic?: string; cognates?: string; collocations?: string; usage_context?: string; fun_fact?: string } | null;
  etymology?: { derivation?: string; pattern?: string; loanwords?: string; cultural_note?: string } | null;
  word_card?: WordCard | null;
  wazn?: string | null;
  wazn_meaning?: string | null;
  source?: string | null;
  intro_kind?: string | null;
  frequency_rank?: number | null;
  frequency_source_count?: number | null;
  test_sentence_id?: number | null;
  max_test_card_distance?: number | null;
}

export interface VerseWord {
  surface_form: string;
  lemma_id: number | null;
  lemma_ar: string | null;
  gloss_en: string | null;
  root: string | null;
  root_meaning: string | null;
  pos: string | null;
  is_function_word: boolean;
}

export interface VerseCard {
  verse_id: number;
  surah: number;
  ayah: number;
  surah_name_ar: string | null;
  surah_name_en: string | null;
  arabic_text: string;
  english_translation: string;
  transliteration: string | null;
  srs_level: number;
  is_new: boolean;
  words: VerseWord[];
}

export interface SentenceReviewSession {
  session_id: string;
  items: SentenceReviewItem[];
  total_due_words: number;
  covered_due_words: number;
  intro_candidates?: IntroCandidate[];
  reintro_cards?: ReintroCard[];
  experiment_intro_cards?: ReintroCard[];
  grammar_intro_needed?: string[];
  grammar_refresher_needed?: string[];
  verse_cards?: VerseCard[];
  /** Phrase cards that replace a sentence card for a missed word's follow-up. */
  followup_fragment_cards?: WrapUpCard[];
  selection_diagnostics?: {
    learning_policy_version?: string;
    low_energy_maintenance_enabled?: boolean;
    daily_intro_cap?: number;
    max_due_words_per_sentence_card?: number | null;
    [key: string]: unknown;
  };
}

export interface GrammarLesson {
  feature_key: string;
  label_en: string;
  label_ar: string | null;
  category: string;
  form_change_type: string | null;
  explanation: string;
  examples: { ar: string; en: string }[];
  tip: string | null;
  introduced_at: string | null;
  times_seen: number;
  times_confused: number;
  comfort_score: number;
  confusion_rate?: number;
  is_refresher?: boolean;
}

export interface ConfusionCaptureIn {
  failed_lemma_id: number;
  capture_method: "suggested_pick" | "free_text";
  confused_with_lemma_id?: number;
  confused_with_text?: string;
  candidates_shown: number[];
}

export type WordFailureCause =
  | "retrieval_lapse"
  | "mixed_up"
  | "unfamiliar_form"
  | "missing_tashkeel";

export interface WordReviewEvidenceIn {
  sentence_word_id: number;
  rating: 1 | 2 | 3;
  surface_form: string;
  rendered_front_form: string;
  default_show_tashkeel: boolean;
  front_initial_tashkeel_visible: boolean;
  front_ever_tashkeel_visible: boolean;
  front_tashkeel_visible_at_answer: boolean;
  front_toggle_count: number;
  answer_revealed: boolean;
  back_tashkeel_visible_at_rating: boolean | null;
  back_toggle_count: number;
  failure_causes: WordFailureCause[];
}

export interface SentenceReviewSubmission {
  sentence_id: number | null;
  sentence_ids?: number[];
  primary_lemma_id: number;
  comprehension_signal: ComprehensionSignal;
  missed_lemma_ids: number[];
  confused_lemma_ids?: number[];
  confusion_candidate_lemma_ids?: Record<number, number[]>;
  confusion_captures?: ConfusionCaptureIn[];
  response_ms: number;
  reading_timing?: import("./review/reading-timer").ReadingTiming;
  session_id: string;
  review_mode: ReviewMode;
  client_review_id?: string;
  audio_play_count?: number;
  lookup_count?: number;
  parent_card_type?: string;
  fragment_id?: number;
  rating2_prompt_shown_sentence_word_ids?: number[];
  failure_cause_prompt_shown_sentence_word_ids?: number[];
  word_evidence_protocol_version?: number;
  word_review_evidence?: WordReviewEvidenceIn[];
}

export interface TextbookBenchmark {
  name: string;
  total_words: number;
  known_count: number;
  coverage_pct: number;
  description?: string;
}

export interface QuranProgress {
  verses_studied: number;
  verses_graduated: number;
  total_verses: number;
  current_surah?: string;
  current_ayah?: number;
  unique_words_in_studied?: number;
  known_word_count?: number;
  word_coverage_pct?: number;
}

export interface ProgressBenchmarks {
  total_words: number;
  total_roots: number;
  textbooks: TextbookBenchmark[];
  quran?: QuranProgress | null;
}

export interface DailyGoal {
  new_words_target: number;
  introduced_today: number;
  introduced_remaining: number;
  new_words_pct: number;
  maintenance_done: number;
  maintenance_remaining: number;
  maintenance_target: number;
  maintenance_pct: number;
  overall_pct: number;
  is_complete: boolean;
  fsrs_reviewed_today: number;
  acquisition_reviewed_today: number;
  fsrs_due: number;
  acquisition_due: number;
  main_maintenance_done: number;
  main_maintenance_remaining: number;
  main_maintenance_target: number;
  slow_lane_done: number;
  slow_lane_budget: number;
  slow_lane_remaining: number;
  intake_gated?: boolean;
}

export interface DebtBreakdown {
  fsrs_due_total: number;
  urgent: number;
  mid: number;
  mature: number;
  untouched_14d: number;
  trend_7d?: number | null;
}

export interface RecoveryStatus {
  active: boolean;
  box1_actionable: number;
  box1_trigger_limit: number;
  box1_reintro_load: number;
  box1_reintro_admission_limit: number;
  box2_due: number;
  box2_limit: number;
  main_fsrs_due: number;
  main_fsrs_limit: number;
  intro_budget_today: number;
  intros_used_today: number;
  reading_cards_today: number;
  reading_cards_for_any_intro: number;
  reading_cards_for_full_budget: number;
  primary_accuracy_today: number | null;
}

export interface BookGapWord {
  lemma_id: number | null;
  display: string;
  gloss_en: string | null;
  tokens: number;
  status: string;
}

export interface BookSourceCohort {
  source: string;
  total: number;
  encountered: number;
  box_1: number;
  box_2: number;
  box_3: number;
  learning: number;
  known: number;
  lapsed: number;
  suspended: number;
}

export interface BookCoverage {
  title: string;
  target_pct: number;
  total_tokens: number;
  covered_tokens: number;
  in_progress_tokens: number;
  gap_tokens: number;
  unmapped_tokens: number;
  covered_pct: number;
  in_progress_pct: number;
  top_gaps: BookGapWord[];
  cohort?: BookSourceCohort | null;
}

export interface FrequencyCoreBand {
  top_n: number;
  learned_count: number;
  pipeline_count: number;
  total_count: number;
  coverage_pct: number;
  introduced_count: number;
  not_introduced_count: number;
  high_confidence_count: number;
  medium_confidence_count: number;
  low_confidence_count: number;
  unmapped_count: number;
  state_counts: Record<string, number>;
}

export interface FrequencyCoreGap {
  core_rank: number;
  lemma_id: number | null;
  display_form: string;
  gloss_en: string | null;
  status: string;
  confidence_tier: string;
  gap_status: string | null;
}

export interface FrequencyCoreProgress {
  total_entries: number;
  learned_prefix_count: number;
  bands: FrequencyCoreBand[];
  next_gaps: FrequencyCoreGap[];
}

export type BookFrequencyState =
  | "firm"
  | "in_review"
  | "acquiring"
  | "suspended"
  | "not_started"
  | "not_in_alif";

export interface BookFrequencyBand extends Record<BookFrequencyState, number> {
  from_rank: number;
  to_rank: number;
  total: number;
  firm_pct: number;
}

export interface BookFrequencyProgress {
  version: string;
  active: boolean;
  bands: BookFrequencyBand[];
}

export interface BookFrequencyWord {
  rank: number;
  lemma_id: number | null;
  lemma_ar: string;
  gloss_en: string | null;
  pos: string | null;
  count: number;
  state: BookFrequencyState;
}

export interface BookFrequencyWords {
  from_rank: number;
  to_rank: number;
  state: BookFrequencyState | null;
  words: BookFrequencyWord[];
}

export interface Analytics {
  stats: {
    total_words: number;
    known: number;
    learning: number;
    new: number;
    due_today: number;
    fsrs_due: number;
    acquisition_due: number;
    fsrs_reviewed_today: number;
    reviews_today: number;
    total_reviews: number;
    lapsed: number;
    acquiring: number;
    encountered: number;
  };
  pace: LearningPace;
  cefr: CEFREstimate;
  daily_history: DailyStats[];
  comprehension_today?: ComprehensionBreakdown;
  graduated_today?: GraduatedWord[];
  introduced_today?: IntroducedBySource[];
  introduced_words_today?: IntroducedWordDetail[];
  calibration_signal?: string;
  total_words_reviewed_7d?: number;
  total_words_reviewed_alltime?: number;
  unique_words_recognized_7d?: number;
  unique_words_recognized_prior_7d?: number;
  benchmarks?: ProgressBenchmarks | null;
  daily_goal?: DailyGoal | null;
  frequency_core?: FrequencyCoreProgress | null;
  quran_core?: FrequencyCoreProgress | null;
  recovery?: RecoveryStatus | null;
  debt?: DebtBreakdown | null;
}

export interface GraduatedWord {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  source?: string | null;
  transliteration?: string | null;
  started_at?: string | null;
}

export interface IntroducedWordDetail {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  source: string;
  transliteration?: string | null;
}

export interface IntroducedBySource {
  source: string;
  count: number;
}

// Deep Analytics types
export interface StabilityBucket {
  label: string;
  count: number;
  min_days: number;
  max_days: number | null;
}

export interface RetentionStats {
  period_days: number;
  total_reviews: number;
  correct_reviews: number;
  retention_pct: number | null;
}

export interface ColdRecallBand {
  label: string;
  min_gap_days: number;
  max_gap_days: number | null;
  total_reviews: number;
  correct_reviews: number;
  retention_pct: number | null;
}

export interface ColdRecallBreakdown {
  period_days: number;
  population: "primary_non_acquisition";
  total_reviews: number;
  correct_reviews: number;
  retention_pct: number | null;
  bands: ColdRecallBand[];
}

export interface StateTransitions {
  period: string;
  new_to_learning: number;
  learning_to_known: number;
  known_to_lapsed: number;
  lapsed_to_learning: number;
}

export interface ComprehensionBreakdown {
  period_days: number;
  understood: number;
  partial: number;
  no_idea: number;
  total: number;
}

export interface StrugglingWord {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  times_seen: number;
  total_encounters: number;
}

export interface RootCoverageData {
  total_roots: number;
  roots_with_known: number;
  roots_fully_mastered: number;
  top_partial_roots: { root: string; root_meaning: string | null; known: number; total: number }[];
}

export interface SessionDetail {
  session_id: string;
  reviewed_at: string;
  sentence_count: number;
  comprehension: Record<string, number>;
  avg_response_ms: number | null;
}

export interface AcquisitionWord {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  acquisition_box: number;
  times_seen: number;
  times_correct: number;
}

export interface RecentGraduation {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  graduated_at: string;
}

export interface AcquisitionPipeline {
  box_1: AcquisitionWord[];
  box_2: AcquisitionWord[];
  box_3: AcquisitionWord[];
  box_1_count: number;
  box_2_count: number;
  box_3_count: number;
  box_1_due: number;
  box_2_due: number;
  box_3_due: number;
  box_1_in_today?: number;
  box_2_in_today?: number;
  box_3_in_today?: number;
  graduated_today?: number;
  recent_graduations: RecentGraduation[];
  flow_history: Array<{
    date: string;
    entered: number;
    box_1_in: number;
    box_2_in: number;
    box_3_in: number;
    graduated: number;
  }>;
}

export interface InsightsData {
  avg_encounters_to_graduation: number | null;
  graduation_rate_pct: number | null;
  best_weekday: { day_name: string; accuracy_pct: number; review_count: number } | null;
  dark_horse_root: { root: string; meaning: string | null; known: number; total: number } | null;
  unique_sentences_reviewed: number;
  total_sentence_reviews: number;
  total_review_cards: number;
  total_passage_cards: number;
  total_arabic_words_read: number;
  total_word_reviews: number;
  forgetting_forecast: { skip_1d: number; skip_3d: number; skip_7d: number };
  record_intro_day: { count: number; date: string } | null;
  record_graduation_day: { count: number; date: string } | null;
}

export interface DeepAnalytics {
  stability_distribution: StabilityBucket[];
  retention_7d: RetentionStats;
  retention_30d: RetentionStats;
  primary_cold_recall_30d: ColdRecallBreakdown;
  transitions_today: StateTransitions;
  transitions_7d: StateTransitions;
  transitions_30d: StateTransitions;
  comprehension_7d: ComprehensionBreakdown;
  comprehension_30d: ComprehensionBreakdown;
  struggling_words: StrugglingWord[];
  root_coverage: RootCoverageData;
  recent_sessions: SessionDetail[];
  acquisition_pipeline?: AcquisitionPipeline;
  insights?: InsightsData;
  book_coverage?: BookCoverage[];
}

export interface StoryWordMeta {
  position: number;
  surface_form: string;
  lemma_id: number | null;
  gloss_en: string | null;
  is_known: boolean;
  is_function_word: boolean;
  name_type: "personal" | "place" | null;
  sentence_index: number;
}

export interface PageReadiness {
  page: number;
  new_words: number;
  learned_words: number;
  unlocked: boolean;
}

export interface StoryListItem {
  id: number;
  title_ar: string | null;
  title_en: string | null;
  source: "generated" | "imported" | "book_ocr";
  status: "active" | "completed" | "suspended" | "generating" | "failed";
  readiness_pct: number;
  unknown_count: number;
  total_words: number;
  format_type?: string | null;
  archived_at?: string | null;
  audio_filename?: string | null;
  page_count?: number | null;
  sentence_count?: number | null;
  sentences_seen?: number | null;
  page_readiness?: PageReadiness[] | null;
  new_total?: number;
  new_learning?: number;
  pages_read?: number | null;
  last_read_page?: number | null;
  next_unread_page?: number | null;
  created_at: string;
  estimated_days_to_ready?: number | null;
}

export interface StoryDetail extends StoryListItem {
  body_ar: string;
  body_en: string | null;
  transliteration: string | null;
  known_count: number;
  cold_unknown_count?: number;
  warm_unknown_count?: number;
  reading_readiness_pct?: number;
  voice_id?: string | null;
  words: StoryWordMeta[];
}

export interface PretestWord {
  lemma_id: number;
  arabic: string;
  gloss_en: string;
  root_ar: string | null;
  token_frequency: number;
}

export interface BookPageWord {
  lemma_id: number;
  arabic: string;
  gloss_en: string | null;
  transliteration: string | null;
  knowledge_state: string | null;
  is_new: boolean;
}

export interface BookPageSentence {
  id: number;
  arabic_text: string;
  english_translation: string | null;
  seen: boolean;
}

export interface BookPageToken {
  position: number;
  sentence_index: number | null;
  surface_form: string;
  lemma_id: number | null;
  lemma_ar: string | null;
  gloss_en: string | null;
  knowledge_state: string | null;
  acquisition_box: number | null;
  stability: number | null;
  show_tashkeel: boolean;
  is_function_word: boolean;
  is_proper_name: boolean;
  is_schedulable: boolean;
  has_full_entry: boolean;
  reader_gloss_eligible: boolean;
}

export interface BookPassage {
  sentence_index: number;
  sentence_indices: number[];
  arabic_text: string;
  english_translation: string | null;
  token_positions: number[];
}

export interface BookPageDetail {
  story_id: number;
  page_number: number;
  source_page_number: number | null;
  pdf_page_number: number | null;
  page_count: number;
  story_title_ar: string | null;
  story_title_en: string | null;
  english_translation: string | null;
  completed: boolean;
  looked_up_lemma_ids: number[];
  completed_sentence_indices: number[];
  resume_sentence_index: number | null;
  resume_token_position: number | null;
  known_count: number;
  new_not_started: number;
  new_learning: number;
  tokens: BookPageToken[];
  words: BookPageWord[];
  sentences: BookPageSentence[];
  passages: BookPassage[];
}

export interface BookPageCompleteResult {
  story_id: number;
  page_number: number;
  sentence_indices: number[];
  passage_token_positions: number[];
  newly_known: number;
  scheduled: number;
  box2_floor: number;
  reviewed_again: number;
  dont_learn: number;
  guided_inert: number;
  guided_started: number;
  skipped: number;
  duplicate: boolean;
}

export interface StoryLookupResult {
  lemma_id: number;
  gloss_en: string | null;
  transliteration: string | null;
  root: string | null;
  pos: string | null;
}

export interface AskAIResponse {
  answer: string;
  conversation_id: string;
}

export interface ChatMessageItem {
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

export interface ConversationSummary {
  conversation_id: string;
  screen: string;
  preview: string;
  created_at: string;
  message_count: number;
}

export interface ConversationDetail {
  conversation_id: string;
  screen: string;
  context_summary: string | null;
  messages: ChatMessageItem[];
}

// --- OCR / Textbook Scanner types ---

export interface ExtractedWord {
  arabic: string;
  arabic_bare: string;
  english: string | null;
  status: "new" | "existing";
  lemma_id: number;
  knowledge_state: string;
  root?: string | null;
  pos?: string | null;
}

export interface PageUploadResult {
  id: number;
  batch_id: string;
  filename: string | null;
  status: "pending" | "processing" | "completed" | "failed";
  new_words: number;
  existing_words: number;
  textbook_page_number: number | null;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
  extracted_words: ExtractedWord[];
}

export interface BatchUploadResult {
  batch_id: string;
  pages: PageUploadResult[];
  total_new: number;
  total_existing: number;
}

export interface BatchSummary {
  batch_id: string;
  page_count: number;
  status: "processing" | "completed" | "failed";
  total_new: number;
  total_existing: number;
  created_at: string;
  pages: PageUploadResult[];
}

// --- Topic / Settings types ---

export interface TopicSettings {
  active_topic: string | null;
  topic_started_at: string | null;
  words_introduced_in_topic: number;
  max_topic_batch: number;
}

export interface TopicInfo {
  domain: string;
  label: string;
  available_words: number;
  learned_words: number;
  eligible: boolean;
}

// --- Root & Pattern Explore types ---

export interface RootListItem {
  root_id: number;
  root: string;
  core_meaning_en: string | null;
  total_words: number;
  known_words: number;
  coverage_pct: number;
  has_enrichment: boolean;
}

export interface RootEnrichment {
  etymology_story: string;
  cultural_significance: string | null;
  literary_examples: string[];
  fun_facts: string[];
  related_roots: string[];
}

export interface RootDetailWord {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  pos: string | null;
  knowledge_state: string | null;
  frequency_rank: number | null;
  transliteration: string | null;
  cefr_level: string | null;
}

export interface RootDetailPattern {
  wazn: string | null;
  wazn_meaning: string | null;
  words: RootDetailWord[];
}

export interface RootShowcaseSentence {
  id: number;
  arabic_text: string;
  transliteration: string | null;
  english_translation: string | null;
  root_word_count: number;
}

export interface RootDetail {
  root_id: number;
  root: string;
  core_meaning_en: string | null;
  enrichment: RootEnrichment | null;
  showcase_sentences: RootShowcaseSentence[];
  patterns: RootDetailPattern[];
  total_words: number;
}

export interface PatternListItem {
  wazn: string;
  wazn_meaning: string | null;
  total_words: number;
  known_words: number;
  coverage_pct: number;
  has_enrichment: boolean;
}

export interface PatternEnrichment {
  explanation: string;
  how_to_recognize: string | null;
  semantic_fields: string[];
  register_notes: string | null;
  example_derivations: {
    root: string;
    word: string;
    gloss: string;
    explanation: string;
  }[];
  fun_facts: string[];
  related_patterns: string[];
}

export interface PatternDetailWord {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  pos: string | null;
  root: string | null;
  root_meaning: string | null;
  knowledge_state: string | null;
  frequency_rank: number | null;
  transliteration: string | null;
  cefr_level: string | null;
}

export interface PatternDetail {
  wazn: string;
  wazn_meaning: string | null;
  enrichment: PatternEnrichment | null;
  words: PatternDetailWord[];
}

// --- Confusion analysis types ---

export interface CliticPart {
  text: string;
  label: string;
  type: "proclitic" | "enclitic";
}

export interface MorphDecomposition {
  prefix_clitics: CliticPart[];
  stem: string;
  suffix_clitics: CliticPart[];
  matched_form_key: string | null;
  matched_form_label: string;
}

export interface SimilarWordItem {
  lemma_id: number;
  lemma_ar: string;
  lemma_ar_bare: string;
  gloss_en: string | null;
  pos: string | null;
  edit_distance: number;
  rasm_distance: number;
  diff_positions: { pos: number; original: string; similar: string }[];
  knowledge_state: string | null;
  key_forms: Record<string, string>;
  match_reason?: string | null;
  matched_form?: string | null;
  matched_form_key?: string | null;
  matched_target?: string | null;
  score?: number | null;
}

export interface PhoneticSimilarItem {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  phonetic_distance: number;
  confused_pairs: string[];
  knowledge_state: string | null;
}

export interface PrefixHint {
  letter: string;
  is_prefix: boolean;
  root_ar: string | null;
  root_meaning: string | null;
  hint_text: string;
}

export interface SurfaceMorphology {
  category:
    | "verb_present"
    | "verb_other"
    | "derived_form"
    | "proclitic"
    | "enclitic"
    | "inflection";
  form_key: string | null;
  explanation: string | null;
}

export interface ConfusionAnalysis {
  confusion_type: "morphological" | "visual" | "both" | null;
  surface_form: string;
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  decomposition: MorphDecomposition | null;
  morphology: SurfaceMorphology | null;
  similar_words: SimilarWordItem[];
  phonetic_similar: PhoneticSimilarItem[];
  prefix_hint: PrefixHint | null;
  /** Which form the sentence shows ("present · they (m.)", "feminine · plural"); null when unsure. */
  form_description?: string | null;
}

export interface WordJourneyItem {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string | null;
  old_state: string;
  new_state: string;
  graduated: boolean;
  old_box: number | null;
  new_box: number | null;
}

export interface SessionSummary {
  word_journeys: WordJourneyItem[];
  sentence_count: number;
  sentences_understood: number;
  sentences_partial: number;
  sentences_no_idea: number;
  avg_response_ms: number | null;
  review_card_count: number;
  passage_card_count: number;
  arabic_word_count: number;
  word_review_count: number;
  word_red_count: number;
  word_yellow_count: number;
  word_green_count: number;
}

export interface PartialRoot {
  root: string;
  root_meaning: string | null;
  known: number;
  total: number;
}

export interface SprintProgress {
  net_today?: number | null;
  net_week?: number | null;
  today: number;
  daily_goal: number;
  week: number;
  weekly_goal: number;
  known: number;
  goal: number;
  starting_known: number;
  pace_known: number;
  deadline: string;
  needed_per_day: number;
}

export interface TodayProgress {
  cards: number;
  /** Distinct words reviewed today that were due or the card's target. */
  due_words: number;
  words_reviewed: number;
  words_correct: number;
  new_words: number;
  moved_up: number;
  graduated: number;
  known: number;
}

export interface SessionEndData {
  word_journeys: WordJourneyItem[];
  sentence_count: number;
  sentences_understood: number;
  sentences_partial: number;
  sentences_no_idea: number;
  avg_response_ms: number | null;
  review_card_count: number;
  passage_card_count: number;
  arabic_word_count: number;
  word_review_count: number;
  word_red_count: number;
  word_yellow_count: number;
  word_green_count: number;
  known_count: number;
  reviews_today: number;
  fsrs_reviewed_today: number;
  fsrs_due: number;
  acquisition_due: number;
  retention_7d_pct: number | null;
  graduated_today_count: number;
  pipeline_box_1: number;
  pipeline_box_2: number;
  pipeline_box_3: number;
  historical_avg_response_ms: number | null;
  top_partial_roots: PartialRoot[];
  graduated_today?: GraduatedWord[];
  introduced_words_today?: IntroducedWordDetail[];
  daily_goal?: DailyGoal | null;
}

// --- Snap-to-read: photo → translation + discoverable vocabulary chips ---

/** One candidate word from the discover/snap pipeline (mirrors the backend
 *  /api/discover words schema). Words already in active learning are excluded
 *  upstream; a chip may reuse lexical metadata from an existing corpus lemma. */
export interface DiscoverWord {
  surface: string;
  surface_forms: string[];
  lemma_ar: string;
  lemma_ar_bare: string;
  root: string | null;
  gloss_en: string | null;
  pos: string | null;
  is_proper_noun: boolean;
  register: string | null;
  dialect: string | null;
  transliteration: string | null;
  freq_rank: number | null;
  count_in_text: number;
  example_ar: string | null;
  lemma_source: string;
  lemma_id?: number | null;
  knowledge_state?: string | null;
  // The meaning in the tapped sentence when it differs from gloss_en (display only).
  gloss_here?: string | null;
  // The set phrase that gives the sentence its meaning; saved with the add context.
  phrase?: { ar: string; en: string } | null;
  // Set when the page check replaced a wrongly matched entry with this word.
  sense_from?: { lemma_id: number; lemma_ar: string; gloss_en: string | null } | null;
}

export interface LookupSense {
  // null when the check failed; the stored entry is then shown unchecked.
  verdict: "fits" | "broader" | "different" | "name" | null;
  gloss_en?: string;
  gloss_from?: string | null;
  written?: boolean;
  // For "different": the word the sentence actually uses (lemma_id null = new).
  word?: DiscoverWord;
}

// Every word of a saved Snap page, matched and sense-checked in the background
// after OCR (GET /api/discover/snaps/{id}/prematch), keyed by Arabic token.
export interface SnapPrematch {
  status: "pending" | "ready" | "failed";
  words?: Record<string, { word: DiscoverWord; sense?: LookupSense }>;
}

// An added word whose saved sentence uses a different word than the entry that
// was enrolled (GET /api/discover/add-checks).
export interface AddCheck {
  id: number;
  source: string;
  surface: string;
  sentence_ar: string;
  created_at: string | null;
  added: DiscoverWord;
  // lemma_id null = not in the vocabulary yet; Switch creates it.
  proposed: DiscoverWord;
}

export interface AddCheckResolved {
  id: number;
  action: "swap" | "keep";
  lemma_id?: number;
  created?: boolean;
  state?: string | null;
  released_lemma_id?: number | null;
}

export interface SnapSentence {
  p: number;
  ar: string;
  en: string;
  links: { ar: string; en: string }[];
}

export interface SnapHistoryItem {
  snap_id: number;
  created_at: string | null;
  preview_en: string;
  preview_ar: string;
}

export interface SnapResult {
  snap_id?: number | null;
  arabic_text: string;
  translation_en: string;
  /** Sentence pairs with Arabic↔English phrase links; may be empty. */
  sentences?: SnapSentence[];
  words: DiscoverWord[];
  count: number;
  /** The suggested words are still being found; reload the page to get them. */
  words_pending?: boolean;
}

export interface DiscoverAddResult {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string;
  source: string;
  created: boolean;
  state: string;
  already_known: boolean;
}

export interface ClipWord {
  t: string;
  s: number;
  e: number;
}

export interface ClipPhrase {
  s: number;
  e: number;
  words: ClipWord[];
}

export interface ClipLine {
  s: number;
  e: number;
  ar: string;
  en: string;
  n: string;
  u?: boolean;
  phrases: ClipPhrase[];
}

export interface ClipVocab {
  ar: string;
  en: string;
  ph: number;
  w: [number, number];
}

export interface ClipProgress {
  stage: number;
  pass_count: number;
  retest_due: boolean;
  next_check_at: string | null;
}

export interface Clip {
  id: string;
  title: string;
  en: string;
  sec: number;
  creator: string;
  lines: ClipLine[];
  vocab: ClipVocab[];
  progress: ClipProgress;
}

export interface ClipCatalogue {
  clips: Clip[];
  core: [string, string, string][];
}

export type ClipEvent =
  | { event: "stage"; stage: number }
  | { event: "blind_rating"; rating: "bits" | "most" | "all" }
  | { event: "pass" };

// --- Dialect Lines (TV episodes and clips, one line at a time) ---

export interface DialectSource {
  id: string;
  title: string;
  group: string;
  audio: string;
}

export interface DialectToken {
  t: string;
  s: number | null;
  e: number | null;
}

export interface DialectLine {
  id: string;
  src: string;
  scene: number;
  st: string;
  who: string;
  ar: string;
  en: string;
  s: number;
  e: number;
  /** Speech segments in source seconds; a pause inside the line is skipped. Absent = [[s, e]]. */
  segs?: [number, number][];
  toks: DialectToken[];
  ex: [string, number, number][];
  hard: boolean;
}

export interface DialectExpression {
  id: string;
  ar: string;
  en: string;
  msa?: string;
  note?: string;
}

export interface DialectCatalogue {
  sources: DialectSource[];
  lines: DialectLine[];
  expressions: DialectExpression[];
}

export type DialectEvent =
  | { event: "play" | "arabic" | "english" }
  | { event: "hard"; hard: boolean };

// --- Pre-read (upcoming book pages) ---

export type PrereadStatus = "uploading" | "reading" | "analyzing" | "applying" | "done" | "failed";

export interface PrereadSummary {
  preread_id: number;
  created_at: string | null;
  status: PrereadStatus;
  page_count: number;
  pages_read: number;
  learn_count: number | null;
  shaky_count: number | null;
  error: string | null;
}

export interface PrereadWord {
  lemma_ar: string;
  lemma_ar_bare: string;
  gloss_en: string | null;
  transliteration?: string | null;
  count_in_text?: number;
  first_page?: number | null;
  importance?: number | null;
  retrievability?: number | null;
  added?: boolean;
  pulled_forward?: boolean;
  error?: string;
}

export interface PrereadDetail extends PrereadSummary {
  pages: { page: number; snap_id: number | null; error: string | null }[];
  result: {
    learn: PrereadWord[];
    shaky: PrereadWord[];
    names: PrereadWord[];
    stats: Record<string, number>;
  } | null;
}
