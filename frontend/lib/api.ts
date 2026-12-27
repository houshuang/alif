import Constants from "expo-constants";
import {
  AttentionDisposition,
  ReviewMode,
  SentenceReviewSession,
  SentenceReviewSubmission,
  Word,
  WordDetail,
  Stats,
  Analytics,
  LearnCandidate,
  IntroduceResult,
  StoryListItem,
  StoryDetail,
  BookPageDetail,
  BookPageCompleteResult,
  StoryLookupResult,
  WordLookupResult,
  WordFailureCause,
  DiscoverWord,
  LookupSense,
  AddCheck,
  AddCheckResolved,
  SnapHistoryItem,
  PrereadSummary,
  PrereadDetail,
  SnapResult,
  SnapPrematch,
  DiscoverAddResult,
  AskAIResponse,
  ConversationSummary,
  ConversationDetail,
  ConfusionAnalysis,
  GrammarLesson,
  DeepAnalytics,
  BatchUploadResult,
  BatchSummary,
  WrapUpCard,
  RecapItem,
  EtymologyData,
  MemoryHooksData,
  TopicSettings,
  TopicInfo,
  WordCategory,
  RootListItem,
  RootDetail,
  PatternListItem,
  PatternDetail,
  SessionSummary,
  SessionEndData,
  TodayProgress,
  SprintProgress,
  PretestWord,
  ClipCatalogue,
  DialectCatalogue,
  DialectEvent,
  ClipEvent,
  ClipProgress,
  BookFrequencyProgress,
  BookFrequencyState,
  BookFrequencyWords,
} from "./types";
import { netStatus } from "./net-status";
import { takePerfDetail } from "./perf-marks";
import { syncEvents } from "./sync-events";
import {
  invalidateSessions,
  invalidateDataCaches,
  cacheSessions,
  getCachedSession,
  getActiveCachedSession,
  getReserveSession,
  countReserveCards,
  pruneReserve,
  markReviewed,
  unmarkReviewed,
  cacheData,
  getCachedData,
  cacheStories,
  getCachedStories,
  cacheStoryDetail,
  getCachedStoryDetail,
  updateCachedStoryStatus,
  cacheWordLookup,
  getCachedWordLookup,
  hasFreshWordLookup,
  type SessionStore,
  flushOfflineWrites,
  cacheWordLookupBatch,
  getCachedSentenceIds,
  markIntroShown,
  cacheGrammarLesson,
} from "./offline-store";
import { enqueueReview, flushQueue, removeFromQueue } from "./sync-queue";

export const BASE_URL =
  Constants.expoConfig?.extra?.apiUrl ?? "http://localhost:8000";

interface RawWord {
  lemma_id: number;
  lemma_ar: string;
  gloss_en: string;
  transliteration: string;
  root: string | null;
  pos: string;
  knowledge_state: string;
  times_seen: number;
  times_correct: number;
  last_reviewed: string | null;
  knowledge_score: number;
  frequency_rank: number | null;
  cefr_level: string | null;
  last_ratings?: number[];
  last_review_gaps?: (number | null)[];
}

interface RawWordDetail extends RawWord {
  attention_disposition?: AttentionDisposition;
  attention_reason?: string | null;
  forms_json: Record<string, string[]> | null;
  forms_translit?: Record<string, string> | null;
  grammar_features: { feature_key: string; category?: string; label_en?: string; label_ar?: string }[];
  root_family: { id: number; arabic: string; english: string; transliteration?: string | null }[];
  root_id?: number | null;
  etymology_json?: EtymologyData | null;
  memory_hooks_json?: MemoryHooksData | null;
  source_info?: { type: string; story_id?: number; story_title?: string } | null;
  word_category?: string | null;
  acquisition_box?: number | null;
  review_history: {
    rating: number;
    reviewed_at: string | null;
    response_ms?: number | null;
    credit_type?: string | null;
    comprehension_signal?: string | null;
    review_mode?: string | null;
    sentence_arabic?: string;
    sentence_english?: string;
  }[];
  sentence_stats: {
    sentence_id: number;
    surface_forms: string[];
    sentence_arabic: string;
    sentence_english?: string;
    sentence_transliteration?: string;
    seen_count: number;
    missed_count: number;
    confused_count: number;
    understood_count: number;
    primary_count: number;
    collateral_count: number;
    accuracy_pct?: number;
    last_reviewed_at?: string;
  }[];
}

interface RawStats {
  total_words: number;
  known: number;
  learning: number;
  new: number;
  due_today: number;
  fsrs_due?: number;
  acquisition_due?: number;
  fsrs_reviewed_today?: number;
  reviews_today: number;
  total_reviews?: number;
  lapsed?: number;
  acquiring?: number;
  encountered?: number;
}

interface WordReviewResult {
  lemma_id: number;
  rating: number;
  credit_type: string;
  new_state: string;
  next_due: string;
}

interface SentencePollResult {
  ready: boolean;
  sentence: {
    sentence_id: number;
    arabic_text: string;
    english_translation: string;
    transliteration: string | null;
    audio_url: string | null;
    words: { lemma_id: number | null; surface_form: string; gloss_en: string | null }[];
  } | null;
}

function generateSessionId(): string {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

export function generateUuid(): string {
  return generateSessionId();
}

// A request that failed without reaching the server (no answer, timeout).
// On trains the phone often reports a connection that carries nothing, so the
// online flag alone cannot be trusted. Any later success clears this.
const NETWORK_FAILURE_WINDOW_MS = 2 * 60 * 1000;
let lastNetworkFailureAt = 0;

export function noteNetworkResult(reachedServer: boolean): void {
  lastNetworkFailureAt = reachedServer ? 0 : Date.now();
}

/** Offline, or a request failed to reach the server within the last two minutes. */
export function networkUnavailable(): boolean {
  return !netStatus.isOnline
    || (lastNetworkFailureAt > 0 && Date.now() - lastNetworkFailureAt < NETWORK_FAILURE_WINDOW_MS);
}

async function fetchApi<T>(
  path: string,
  options?: RequestInit & { timeoutMs?: number }
): Promise<T> {
  const { timeoutMs, ...fetchOptions } = options ?? {};
  let controller: AbortController | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;

  if (timeoutMs) {
    controller = new AbortController();
    timer = setTimeout(() => controller!.abort(), timeoutMs);
    fetchOptions.signal = controller.signal;
  }

  try {
    let res: Response;
    try {
      res = await fetch(`${BASE_URL}${path}`, {
        ...fetchOptions,
        headers: {
          "Content-Type": "application/json",
          ...fetchOptions?.headers,
        },
      });
    } catch (error) {
      noteNetworkResult(false);
      throw error;
    }
    noteNetworkResult(true);
    if (!res.ok) {
      const text = await res.text().catch(() => "Unknown error");
      throw new Error(`API error ${res.status}: ${text}`);
    }
    return res.json();
  } finally {
    if (timer) clearTimeout(timer);
  }
}

export async function getWords(): Promise<Word[]> {
  try {
    const raw = await fetchApi<RawWord[]>("/api/words?limit=200");
    const words = raw.map((w) => ({
      id: w.lemma_id,
      arabic: w.lemma_ar,
      english: w.gloss_en || "",
      transliteration: w.transliteration || "",
      root: w.root,
      pos: w.pos || "",
      state: (w.knowledge_state || "new") as Word["state"],
      due_date: null,
      times_seen: w.times_seen || 0,
      times_correct: w.times_correct || 0,
      last_reviewed: w.last_reviewed || null,
      knowledge_score: w.knowledge_score || 0,
      frequency_rank: w.frequency_rank ?? null,
      cefr_level: w.cefr_level ?? null,
      last_ratings: w.last_ratings || [],
      last_review_gaps: w.last_review_gaps || [],
    }));
    cacheData("words", words).catch(() => {});
    return words as Word[];
  } catch (e) {
    const cached = await getCachedData<Word[]>("words");
    if (cached) return cached;
    throw e;
  }
}

export async function getFunctionWords(): Promise<Word[]> {
  const raw = await fetchApi<RawWord[]>("/api/words?limit=200&category=function");
  return raw.map((w) => ({
    id: w.lemma_id,
    arabic: w.lemma_ar,
    english: w.gloss_en || "",
    transliteration: w.transliteration || "",
    root: w.root,
    pos: w.pos || "",
    state: (w.knowledge_state || "new") as Word["state"],
    due_date: null,
    times_seen: w.times_seen || 0,
    times_correct: w.times_correct || 0,
    last_reviewed: w.last_reviewed || null,
    knowledge_score: w.knowledge_score || 0,
    frequency_rank: w.frequency_rank ?? null,
    cefr_level: w.cefr_level ?? null,
    last_ratings: w.last_ratings || [],
    last_review_gaps: w.last_review_gaps || [],
  }));
}

export interface ProperName {
  surface_form: string;
  gloss_en: string;
  name_type: "personal" | "place";
  story_id: number;
  story_title: string | null;
}

export async function getProperNames(): Promise<ProperName[]> {
  return fetchApi<ProperName[]>("/api/words?category=names");
}

export async function getWordDetail(id: number): Promise<WordDetail> {
  const w = await fetchApi<RawWordDetail>(`/api/words/${id}`);
  return {
    attention_disposition: w.attention_disposition ?? "maintain",
    attention_reason: w.attention_reason ?? null,
    id: w.lemma_id,
    arabic: w.lemma_ar,
    english: w.gloss_en || "",
    transliteration: w.transliteration || "",
    root: w.root,
    pos: w.pos || "",
    state: (w.knowledge_state || "new") as Word["state"],
    due_date: null,
    times_seen: w.times_seen || 0,
    times_correct: w.times_correct || 0,
    last_reviewed: w.last_reviewed || null,
    knowledge_score: w.knowledge_score || 0,
    frequency_rank: w.frequency_rank ?? null,
    cefr_level: w.cefr_level ?? null,
    times_reviewed: w.times_seen || 0,
    correct_count: w.times_correct || 0,
    forms_json: w.forms_json || null,
    forms_translit: w.forms_translit || null,
    grammar_features: (w.grammar_features || []).map((g) => ({
      feature_key: g.feature_key,
      category: g.category ?? null,
      label_en: g.label_en || g.feature_key,
      label_ar: g.label_ar ?? null,
    })),
    root_family: (w.root_family || []).map((f) => ({
      id: f.id,
      arabic: f.arabic,
      english: f.english,
      transliteration: f.transliteration || null,
    })),
    review_history: (w.review_history || []).map((h) => ({
      rating: h.rating,
      reviewed_at: h.reviewed_at,
      response_ms: h.response_ms ?? null,
      credit_type: h.credit_type ?? null,
      comprehension_signal: h.comprehension_signal ?? null,
      review_mode: h.review_mode ?? null,
      sentence_arabic: h.sentence_arabic,
      sentence_english: h.sentence_english,
    })),
    sentence_stats: (w.sentence_stats || []).map((s) => ({
      sentence_id: s.sentence_id,
      surface_forms: s.surface_forms || [],
      sentence_arabic: s.sentence_arabic || "",
      sentence_english: s.sentence_english ?? null,
      sentence_transliteration: s.sentence_transliteration ?? null,
      seen_count: s.seen_count || 0,
      missed_count: s.missed_count || 0,
      confused_count: s.confused_count || 0,
      understood_count: s.understood_count || 0,
      primary_count: s.primary_count || 0,
      collateral_count: s.collateral_count || 0,
      accuracy_pct: s.accuracy_pct ?? null,
      last_reviewed_at: s.last_reviewed_at ?? null,
    })),
    root_id: w.root_id ?? null,
    source_info: w.source_info ?? null,
    word_category: (w.word_category as WordCategory) ?? null,
    etymology_json: w.etymology_json ?? null,
    memory_hooks_json: w.memory_hooks_json ?? null,
    acquisition_box: w.acquisition_box ?? null,
  };
}

export async function getStats(): Promise<Stats> {
  try {
    const raw = await fetchApi<RawStats>("/api/stats");
    const stats = {
      total_words: raw.total_words,
      known_words: raw.known,
      learning_words: raw.learning,
      new_words: raw.new,
      due_today: raw.due_today,
      fsrs_due: raw.fsrs_due ?? 0,
      acquisition_due: raw.acquisition_due ?? 0,
      fsrs_reviewed_today: raw.fsrs_reviewed_today ?? 0,
      reviews_today: raw.reviews_today,
      streak_days: 0,
      total_reviews: raw.total_reviews ?? 0,
      lapsed: raw.lapsed ?? 0,
      acquiring: raw.acquiring ?? 0,
      encountered: raw.encountered ?? 0,
    };
    cacheData("stats", stats).catch(() => {});
    return stats;
  } catch (e) {
    const cached = await getCachedData<Stats>("stats");
    if (cached) return cached;
    throw e;
  }
}

export async function getAnalytics(): Promise<Analytics> {
  try {
    const data = await fetchApi<Analytics>("/api/stats/analytics");
    cacheData("analytics", data).catch(() => {});
    return data;
  } catch (e) {
    const cached = await getCachedData<Analytics>("analytics");
    if (cached) return cached;
    throw e;
  }
}

export async function getBookFrequency(): Promise<BookFrequencyProgress> {
  try {
    const data = await fetchApi<BookFrequencyProgress>("/api/stats/book-frequency");
    cacheData("book-frequency", data).catch(() => {});
    return data;
  } catch (e) {
    const cached = await getCachedData<BookFrequencyProgress>("book-frequency");
    if (cached) return cached;
    throw e;
  }
}

export async function getBookFrequencyWords(
  fromRank: number,
  toRank: number,
  state?: BookFrequencyState
): Promise<BookFrequencyWords> {
  const query = `from_rank=${fromRank}&to_rank=${toRank}${state ? `&state=${state}` : ""}`;
  return fetchApi<BookFrequencyWords>(`/api/stats/book-frequency/words?${query}`);
}

export async function getNextWords(
  count: number = 3
): Promise<{ words: LearnCandidate[]; active_topic: string | null }> {
  const data = await fetchApi<{ words: LearnCandidate[]; active_topic: string | null }>(
    `/api/learn/next-words?count=${count}`
  );
  return data;
}

export async function introduceWord(
  lemmaId: number
): Promise<IntroduceResult> {
  await enqueueReview("introduce_word", { lemma_id: lemmaId }, generateUuid());
  if (netStatus.isOnline) {
    flushQueue().catch(() => {});
  }
  return { lemma_id: lemmaId, state: "acquiring", already_known: false };
}

export async function submitQuizResult(
  lemmaId: number,
  gotIt: boolean
): Promise<{ lemma_id: number; new_state: string; next_due: string }> {
  return fetchApi("/api/learn/quiz-result", {
    method: "POST",
    body: JSON.stringify({ lemma_id: lemmaId, got_it: gotIt }),
  });
}

export async function neverShowWord(lemmaId: number): Promise<{ lemma_id: number; state: string }> {
  return fetchApi("/api/learn/suspend", {
    method: "POST",
    body: JSON.stringify({ lemma_id: lemmaId }),
  });
}

export async function getLemmaSentence(
  lemmaId: number
): Promise<SentencePollResult> {
  return fetchApi(`/api/learn/sentences/${lemmaId}`);
}

// One bounded background job per mode. A failed job may retry on the next
// resume/end-of-queue trigger; successful refreshes are throttled on app resume.
const prefetchInFlight = new Map<ReviewMode, Promise<void>>();
const lastPrefetchedAt = new Map<ReviewMode, number>();
const PREFETCH_REFRESH_MS = 5 * 60 * 1000;

function backgroundPrefetch(mode: ReviewMode): void {
  void prefetchSessions(mode).catch(() => {});
}

export async function fetchFreshSession(
  mode: ReviewMode = "reading"
): Promise<SentenceReviewSession> {
  // "Next Session" deliberately prefers current server state while online,
  // but it must still consume the downloaded queue in airplane mode (or while
  // NetInfo briefly overestimates reachability). The former implementation
  // always fetched and therefore stranded a perfectly valid offline cache.
  if (networkUnavailable()) {
    const cached = await getCachedSession(mode, true) ?? await getReserveSession(mode);
    if (cached && cached.items.length > 0) {
      backgroundPrefetch(mode);
      return cached;
    }
  }
  if (!netStatus.isOnline) {
    const cached = await getCachedSession(mode, true) ?? await getReserveSession(mode);
    if (cached && cached.items.length > 0) return cached;
    throw new Error("No sessions available offline");
  }

  try {
    const data = await fetchApi<SentenceReviewSession>(
      `/api/review/next-sentences?limit=10&mode=${mode}`,
      { timeoutMs: 12_000 }
    );
    const session = { ...data, session_id: data.session_id || generateSessionId() };
    cacheSessions(mode, [session]).catch(() => {});
    prefetchWordLookupsForSession(session).catch(() => {});
    backgroundPrefetch(mode);
    return session;
  } catch (error) {
    const cached = await getCachedSession(mode, true) ?? await getReserveSession(mode);
    if (cached && cached.items.length > 0) {
      console.warn("Fresh session fetch failed, using offline cache:", error);
      return cached;
    }
    throw error;
  }
}

export async function getSentenceReviewSession(
  mode: ReviewMode = "reading"
): Promise<SentenceReviewSession> {
  // Resume the owned queue before considering newer speculative downloads.
  // Age and small tails affect refresh priority, never whether content can show.
  const cached = await getActiveCachedSession(mode)
    ?? await getCachedSession(mode)
    ?? await getCachedSession(mode, true);
  if (cached && cached.items.length > 0) {
    backgroundPrefetch(mode);
    return cached;
  }
  if (networkUnavailable()) {
    const reserve = await getReserveSession(mode);
    if (reserve && reserve.items.length > 0) {
      backgroundPrefetch(mode);
      return reserve;
    }
    if (!netStatus.isOnline) throw new Error("No sessions available offline");
  }

  try {
    const data = await fetchApi<SentenceReviewSession>(
      `/api/review/next-sentences?limit=10&mode=${mode}`,
      { timeoutMs: 12_000 }
    );
    const session = { ...data, session_id: data.session_id || generateSessionId() };
    await cacheSessions(mode, [session]).catch(() => {});
    prefetchWordLookupsForSession(session).catch(() => {});
    backgroundPrefetch(mode);
    return session;
  } catch (e) {
    // On timeout or network error, fall back to the offline reserve
    const stale = await getReserveSession(mode);
    if (stale && stale.items.length > 0) {
      console.warn("Session fetch failed, using stale cache:", e);
      return stale;
    }
    throw e; // No cache available — propagate the error
  }
}

export async function submitSentenceReview(
  submission: SentenceReviewSubmission,
  explicitClientReviewId?: string
): Promise<{ word_results: WordReviewResult[]; clientReviewId: string }> {
  const clientReviewId = explicitClientReviewId || submission.client_review_id || generateUuid();

  // Both start before either is awaited, so an undo issued right after this
  // call is ordered after them (queue lock, in-memory reviewed set).
  const queued = enqueueReview("sentence", {
    sentence_id: submission.sentence_id,
    sentence_ids: submission.sentence_ids,
    primary_lemma_id: submission.primary_lemma_id,
    comprehension_signal: submission.comprehension_signal,
    missed_lemma_ids: submission.missed_lemma_ids,
    confused_lemma_ids: submission.confused_lemma_ids,
    confusion_candidate_lemma_ids: submission.confusion_candidate_lemma_ids,
    confusion_captures: submission.confusion_captures,
    response_ms: submission.response_ms,
    reading_timing: submission.reading_timing,
    session_id: submission.session_id,
    review_mode: submission.review_mode,
    audio_play_count: submission.audio_play_count,
    lookup_count: submission.lookup_count,
    parent_card_type: submission.parent_card_type,
    fragment_id: submission.fragment_id,
    rating2_prompt_shown_sentence_word_ids:
      submission.rating2_prompt_shown_sentence_word_ids,
    failure_cause_prompt_shown_sentence_word_ids:
      submission.failure_cause_prompt_shown_sentence_word_ids,
    word_evidence_protocol_version: submission.word_evidence_protocol_version,
    word_review_evidence: submission.word_review_evidence,
  }, clientReviewId);

  const marked = markReviewed(
    submission.session_id,
    submission.sentence_id,
    submission.primary_lemma_id,
    submission.review_mode,
    submission.sentence_ids
  );
  await Promise.all([queued, marked]);

  if (netStatus.isOnline) {
    flushQueue().catch((e) => console.warn("sync flush failed:", e));
  }

  return { word_results: [], clientReviewId };
}

export async function undoSentenceReview(
  clientReviewId: string,
  sessionId: string,
  sentenceId: number | null,
  primaryLemmaId: number,
  mode: ReviewMode = "reading",
  sentenceIds?: number[]
): Promise<void> {
  // Remove from local queue if not yet flushed
  await removeFromQueue(clientReviewId);

  // Unmark as reviewed so card can reappear
  await unmarkReviewed(sessionId, sentenceId, primaryLemmaId, mode, sentenceIds);

  // Call backend undo (idempotent — no-op if review wasn't flushed yet)
  try {
    await fetchApi("/api/review/undo-sentence", {
      method: "POST",
      body: JSON.stringify({ client_review_id: clientReviewId }),
    });
  } catch (e) {
    console.warn("undo-sentence backend call failed:", e);
  }
}

export function prefetchSessions(mode: ReviewMode, force = false): Promise<void> {
  if (!netStatus.isOnline) return Promise.resolve();
  const pending = prefetchInFlight.get(mode);
  if (pending) return pending;
  const last = lastPrefetchedAt.get(mode);
  if (!force && last !== undefined && Date.now() - last < PREFETCH_REFRESH_MS) return Promise.resolve();
  const job = (async () => {
    const fetched = await deepPrefetchSessions(mode, 1, undefined, false);
    if (fetched > 0) lastPrefetchedAt.set(mode, Date.now());
  })().finally(() => { prefetchInFlight.delete(mode); });
  prefetchInFlight.set(mode, job);
  return job;
}

// Enough downloaded cards to keep practising through a long signal loss
// (train, flight). Replaced every few hours so it follows what is due.
// Filled only while the app is in the background (see topUpOfflineReserve
// callers): downloading during practice made taps and card changes lag.
export const OFFLINE_RESERVE_TARGET_CARDS = 30;
export const OFFLINE_RESERVE_MAX_AGE_MS = 3 * 60 * 60 * 1000;
const OFFLINE_RESERVE_MAX_FETCHES = 5;

let reserveInFlight: Promise<number> | null = null;

/**
 * Download reserve queues until it holds the target; old reserve goes only
 * once replaced. Each queue is written as soon as it arrives, because iOS may
 * suspend the app at any moment while it is in the background. Reserve
 * queues carry no word-detail downloads: offline, a tap shows the gloss,
 * root and transliteration the queue already holds.
 */
export function topUpOfflineReserve(mode: ReviewMode): Promise<number> {
  if (reserveInFlight) return reserveInFlight;
  reserveInFlight = (async () => {
    let fetched = 0;
    for (let i = 0; i < OFFLINE_RESERVE_MAX_FETCHES; i++) {
      if (!netStatus.isOnline) break;
      if (await countReserveCards(mode, OFFLINE_RESERVE_MAX_AGE_MS) >= OFFLINE_RESERVE_TARGET_CARDS) break;
      if (await deepPrefetchSessions(mode, 1, undefined, false, true) === 0) break;
      await flushOfflineWrites();
      fetched++;
    }
    if (await countReserveCards(mode, OFFLINE_RESERVE_MAX_AGE_MS) >= OFFLINE_RESERVE_TARGET_CARDS) {
      await pruneReserve(mode, OFFLINE_RESERVE_MAX_AGE_MS);
      await flushOfflineWrites();
    }
    return fetched;
  })().finally(() => { reserveInFlight = null; });
  return reserveInFlight;
}

export async function warmSentences(): Promise<void> {
  try {
    await fetchApi("/api/review/warm-sentences", { method: "POST" });
  } catch {}
}

export async function deepPrefetchSessions(
  mode: ReviewMode,
  count: number = 6,
  onProgress?: (fetched: number) => void,
  waitForLookups: boolean = true,
  reserve: SessionStore = false,
): Promise<number> {
  // Collect sentence IDs from already-cached sessions to get diverse results
  const excludeIds = await getCachedSentenceIds(mode, !!reserve);
  let fetched = 0;

  for (let i = 0; i < count; i++) {
    try {
      // Delay between prefetch requests to avoid SQLite locking
      if (i > 0) await new Promise(r => setTimeout(r, 500));
      const excludeParam = excludeIds.size > 0
        ? `&${Array.from(excludeIds).map(id => `exclude=${id}`).join('&')}`
        : '';
      const data = await fetchApi<SentenceReviewSession>(
        `/api/review/next-sentences?limit=10&mode=${mode}&prefetch=true${excludeParam}`,
        { timeoutMs: 12_000 }
      );
      if (!data.items || data.items.length === 0) break;
      const session = { ...data, session_id: data.session_id || generateSessionId() };
      await cacheSessions(mode, [session], false, reserve);
      if (waitForLookups) await prefetchWordLookupsForSession(session);
      else if (!reserve) prefetchWordLookupsForSession(session).catch(() => {});

      // Add new sentence IDs to exclusion set for next iteration
      for (const item of session.items) {
        const ids = item.sentence_ids?.length ? item.sentence_ids : [item.sentence_id];
        for (const id of ids) {
          if (id != null) excludeIds.add(id);
        }
      }
      fetched++;
      onProgress?.(fetched);
    } catch {
      break;
    }
  }
  return fetched;
}

export async function prefetchWordLookupsForSession(
  session: SentenceReviewSession
): Promise<void> {
  const lemmaIds = new Set<number>();
  for (const item of session.items) {
    for (const word of item.words) {
      if (word.lemma_id != null) {
        lemmaIds.add(word.lemma_id);
      }
    }
  }

  const ids = Array.from(lemmaIds);
  const BATCH_SIZE = 5;
  const results: Record<number, WordLookupResult> = {};

  for (let i = 0; i < ids.length; i += BATCH_SIZE) {
    const batch = ids.slice(i, i + BATCH_SIZE);
    const promises = batch.map(async (id) => {
      if (await hasFreshWordLookup(id)) return;
      try {
        const result = await fetchApi<WordLookupResult>(`/api/review/word-lookup/${id}`);
        results[id] = result;
      } catch {}
    });
    await Promise.all(promises);
  }

  if (Object.keys(results).length > 0) {
    await cacheWordLookupBatch(results);
  }
}

// --- Wrap-up & Recap ---

export async function getWrapUpCards(
  seenLemmaIds: number[],
  missedLemmaIds: number[],
  sessionId?: string,
  checkpoint = false,
): Promise<WrapUpCard[]> {
  const data = await fetchApi<{ cards: WrapUpCard[] }>("/api/review/wrap-up", {
    method: "POST",
    // A quick check blanks the screen while it loads; never wait long for it.
    timeoutMs: checkpoint ? 6_000 : 12_000,
    body: JSON.stringify({
      seen_lemma_ids: seenLemmaIds,
      missed_lemma_ids: missedLemmaIds,
      session_id: sessionId,
      checkpoint,
    }),
  });
  return data.cards;
}

export async function getRecapItems(
  lastSessionLemmaIds: number[]
): Promise<{ items: RecapItem[]; recap_word_count: number }> {
  return fetchApi("/api/review/recap", {
    method: "POST",
    body: JSON.stringify({ last_session_lemma_ids: lastSessionLemmaIds }),
  });
}

// --- Stories ---

export async function getStories(): Promise<StoryListItem[]> {
  try {
    const data = await fetchApi<StoryListItem[]>("/api/stories");
    cacheStories(data).catch(() => {});
    return data;
  } catch (e) {
    const cached = await getCachedStories();
    if (cached) return cached;
    throw e;
  }
}

export async function getStoryDetail(id: number): Promise<StoryDetail> {
  try {
    const data = await fetchApi<StoryDetail>(`/api/stories/${id}`);
    cacheStoryDetail(data).catch(() => {});
    return data;
  } catch (e) {
    const cached = await getCachedStoryDetail(id);
    if (cached) return cached;
    throw e;
  }
}

export async function getBookPageDetail(storyId: number, page: number): Promise<BookPageDetail> {
  return fetchApi<BookPageDetail>(`/api/stories/${storyId}/pages/${page}`);
}

export async function completeBookPage(
  storyId: number,
  page: number,
  lookedUpLemmaIds: number[],
  readingTimeMs?: number,
): Promise<BookPageCompleteResult> {
  return fetchApi<BookPageCompleteResult>(
    `/api/stories/${storyId}/pages/${page}/complete`,
    {
      method: "POST",
      body: JSON.stringify({
        looked_up_lemma_ids: lookedUpLemmaIds,
        reading_time_ms: readingTimeMs ?? null,
        client_review_id: `book:${storyId}:page:${page}`,
      }),
    },
  );
}

export async function completeBookPassage(
  storyId: number,
  page: number,
  evidence: {
    reader_policy: "clean" | "guided";
    sentence_indices: number[];
    passage_token_positions: number[];
    unknown_lemma_ids: number[];
    unknown_token_positions: number[];
    dont_learn_token_positions: number[];
    learn_token_positions: number[];
    reading_time_ms?: number;
    client_review_id: string;
  },
): Promise<BookPageCompleteResult> {
  return fetchApi<BookPageCompleteResult>(
    `/api/stories/${storyId}/pages/${page}/complete`,
    {
      method: "POST",
      body: JSON.stringify({
        looked_up_lemma_ids: [],
        ...evidence,
        reading_time_ms: evidence.reading_time_ms ?? null,
      }),
    },
  );
}

export async function generateStory(opts?: {
  difficulty?: string;
  length?: string;
  topic?: string;
  format_type?: string;
}): Promise<{ id: number; status: string }> {
  return fetchApi<{ id: number; status: string }>("/api/stories/generate", {
    method: "POST",
    body: JSON.stringify({
      difficulty: opts?.difficulty || "beginner",
      length: opts?.length || "medium",
      topic: opts?.topic || null,
      format_type: opts?.format_type || "standard",
    }),
  });
}

export async function importStory(arabicText: string, title?: string): Promise<StoryDetail> {
  return fetchApi<StoryDetail>("/api/stories/import", {
    method: "POST",
    body: JSON.stringify({ arabic_text: arabicText, title }),
  });
}

export async function importBook(
  imageUris: string[],
  title?: string
): Promise<StoryDetail> {
  const formData = new FormData();
  for (const uri of imageUris) {
    const filename = uri.split("/").pop() || "page.jpg";
    const match = /\.(\w+)$/.exec(filename);
    const type = match ? `image/${match[1]}` : "image/jpeg";
    formData.append("files", { uri, name: filename, type } as any);
  }

  let url = `${BASE_URL}/api/books/import`;
  if (title) {
    url += `?title=${encodeURIComponent(title)}`;
  }

  const res = await fetch(url, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "Unknown error");
    throw new Error(`API error ${res.status}: ${text}`);
  }
  return res.json();
}

function isLikelyNetworkError(error: unknown): boolean {
  if (!(error instanceof Error)) return false;
  const msg = error.message.toLowerCase();
  return (
    msg.includes("network request failed") ||
    msg.includes("failed to fetch") ||
    msg.includes("network error") ||
    msg.includes("request timed out")
  );
}

async function postStoryAction(
  storyId: number,
  action: string,
  queueType: "story_complete",
  lookedUpLemmaIds: number[],
  readingTimeMs?: number
): Promise<"synced" | "queued"> {
  const body = {
    looked_up_lemma_ids: lookedUpLemmaIds,
    reading_time_ms: readingTimeMs,
  };

  try {
    const res = await fetch(`${BASE_URL}/api/stories/${storyId}/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (res.ok || res.status === 409) {
      return "synced";
    }
    const text = await res.text().catch(() => "Unknown error");
    throw new Error(`API error ${res.status}: ${text}`);
  } catch (e) {
    if (!isLikelyNetworkError(e)) {
      throw e;
    }
    await enqueueReview(queueType, {
      story_id: storyId,
      looked_up_lemma_ids: lookedUpLemmaIds,
      reading_time_ms: readingTimeMs,
    }, generateUuid());
    if (netStatus.isOnline) {
      flushQueue().catch(() => {});
    }
    return "queued";
  }
}

export async function completeStory(storyId: number, lookedUpLemmaIds: number[], readingTimeMs?: number): Promise<void> {
  const result = await postStoryAction(
    storyId,
    "complete",
    "story_complete",
    lookedUpLemmaIds,
    readingTimeMs
  );
  if (result === "synced") {
    updateCachedStoryStatus(storyId, "completed").catch(() => {});
  }
}

export async function deleteStory(storyId: number): Promise<void> {
  await fetchApi(`/api/stories/${storyId}`, { method: "DELETE" });
}

export async function suspendStory(storyId: number): Promise<{ story_id: number; status: string }> {
  return fetchApi(`/api/stories/${storyId}/suspend`, { method: "POST" });
}

export async function archiveStory(storyId: number): Promise<{ story_id: number; archived: boolean }> {
  return fetchApi(`/api/stories/${storyId}/archive`, { method: "POST" });
}

export async function markStoryHeard(storyId: number): Promise<{ story_id: number; words_heard: number }> {
  return fetchApi(`/api/stories/${storyId}/mark-heard`, { method: "POST" });
}

export async function lookupStoryWord(storyId: number, lemmaId: number, position: number): Promise<StoryLookupResult> {
  return fetchApi<StoryLookupResult>(`/api/stories/${storyId}/lookup`, {
    method: "POST",
    body: JSON.stringify({ lemma_id: lemmaId, position }),
  });
}

export async function getStoryReadiness(storyId: number): Promise<{ readiness_pct: number; unknown_count: number }> {
  return fetchApi(`/api/stories/${storyId}/readiness`);
}

export async function getPretestWords(storyId: number): Promise<PretestWord[]> {
  return fetchApi<PretestWord[]>(`/api/stories/${storyId}/pretest-words`);
}

export async function prefetchStoryDetails(stories: StoryListItem[]): Promise<void> {
  for (const story of stories) {
    try {
      const data = await fetchApi<StoryDetail>(`/api/stories/${story.id}`);
      await cacheStoryDetail(data);
    } catch {
      break;
    }
  }
}

// --- Confusion help ---

export async function getConfusionHelp(
  lemmaId: number,
  surfaceForm: string,
): Promise<ConfusionAnalysis | null> {
  try {
    return await fetchApi<ConfusionAnalysis>(
      `/api/review/confusion-help/${lemmaId}?surface_form=${encodeURIComponent(surfaceForm)}`
    );
  } catch {
    return null;
  }
}

// --- Review word lookup (with cache) ---

export async function lookupReviewWord(lemmaId: number): Promise<WordLookupResult> {
  const cached = await getCachedWordLookup(lemmaId);
  // Bypass cache if the cached result has no gloss (backend may have fixed it since)
  if (cached && cached.gloss_en) return cached;
  try {
    const result = await fetchApi<WordLookupResult>(`/api/review/word-lookup/${lemmaId}`);
    cacheWordLookup(lemmaId, result).catch(() => {});
    return result;
  } catch (e) {
    const stale = await getCachedWordLookup(lemmaId, true);
    if (stale) return stale;
    throw e;
  }
}

// --- Chat ---

export async function askAI(
  question: string,
  context: string,
  screen: string,
  conversationId?: string
): Promise<AskAIResponse> {
  return fetchApi<AskAIResponse>("/api/chat/ask", {
    method: "POST",
    body: JSON.stringify({ question, context, screen, conversation_id: conversationId }),
    timeoutMs: 30_000,
  });
}

export async function getChatConversations(): Promise<ConversationSummary[]> {
  return fetchApi<ConversationSummary[]>("/api/chat/conversations");
}

export async function getChatConversation(conversationId: string): Promise<ConversationDetail> {
  return fetchApi<ConversationDetail>(`/api/chat/conversations/${conversationId}`);
}

// --- Grammar ---

export async function getGrammarLesson(featureKey: string): Promise<GrammarLesson> {
  const lesson = await fetchApi<GrammarLesson>(`/api/grammar/lesson/${featureKey}`, { timeoutMs: 12_000 });
  await cacheGrammarLesson(featureKey, lesson).catch(() => {});
  return lesson;
}

export async function introduceGrammarFeature(featureKey: string): Promise<{ feature_key: string; introduced_at: string }> {
  await enqueueReview("grammar_intro", { feature_key: featureKey }, generateUuid());
  if (netStatus.isOnline) {
    flushQueue().catch(() => {});
  }
  return { feature_key: featureKey, introduced_at: new Date().toISOString() };
}

export async function getDeepAnalytics(): Promise<DeepAnalytics> {
  return fetchApi<DeepAnalytics>("/api/stats/deep-analytics");
}

export async function getSessionSummary(sessionId: string): Promise<SessionSummary> {
  return fetchApi<SessionSummary>(`/api/review/session-summary/${sessionId}`);
}

export function getSprintProgress(): Promise<SprintProgress | null> {
  return fetchApi<SprintProgress | null>("/api/review/sprint", { timeoutMs: 5_000 });
}

export async function getTodayProgress(): Promise<TodayProgress> {
  return fetchApi<TodayProgress>("/api/review/today", { timeoutMs: 5_000 });
}

export async function getSessionEnd(sessionId: string): Promise<SessionEndData> {
  return fetchApi<SessionEndData>(`/api/review/session-end/${sessionId}`);
}

export async function acknowledgeReintro(
  lemmaId: number,
  sessionId?: string,
  clientReviewId?: string,
): Promise<{ status: string; result: string; lemma_id: number }> {
  const crid = clientReviewId || generateUuid();
  await enqueueReview("reintro_result", {
    lemma_id: lemmaId,
    result: "acknowledged",
    session_id: sessionId,
    client_review_id: crid,
  }, crid);
  if (netStatus.isOnline) {
    flushQueue().catch(() => {});
  }
  return { status: "queued", result: "acknowledged", lemma_id: lemmaId };
}

export interface CardShownPayload {
  card_type: "intro" | "sentence" | "passage" | "reintro" | "verse" | "grammar" | "wrapup" | "checkpoint" | "followup_fragment" | "progress" | "snap_tap" | "grammar_check";
  session_id?: string | null;
  lemma_id?: number | null;
  sentence_id?: number | null;
  card_index?: number | null;
  total_cards?: number | null;
  detail?: Record<string, unknown> | null;
}

/** Fire-and-forget: tell the backend the user is now seeing this card. */
export function logCardShown(payload: CardShownPayload): void {
  // Taken even offline, so timings never pile up across cards.
  const perf = takePerfDetail();
  if (!netStatus.isOnline) return;
  // Window size and text scale, so a layout complaint can be checked against
  // the screen the learner actually had.
  let screen: { w: number; h: number; fs: number } | undefined;
  try {
    // Required here so plain-Node tests that load this module need no RN transform.
    const { width, height, fontScale } = require("react-native").Dimensions.get("window");
    screen = { w: Math.round(width), h: Math.round(height), fs: Math.round(fontScale * 100) / 100 };
  } catch {
    screen = undefined;
  }
  fetch(`${BASE_URL}/api/review/log-card-shown`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...payload, detail: { ...(payload.detail ?? {}), screen, ...(perf ? { perf } : {}) } }),
  }).catch(() => {});
}

export async function acknowledgeExperimentIntro(
  lemmaId: number,
  sessionId?: string,
): Promise<{ status: string }> {
  // Persist the lemma_id so cached sessions (loaded after iOS suspend / app
  // restart) don't replay the intro card. The useRef-only dedup in index.tsx
  // resets on component remount and was insufficient.
  await markIntroShown(lemmaId);
  await enqueueReview("experiment_intro_ack", {
    lemma_id: lemmaId,
    session_id: sessionId,
  }, generateUuid());
  if (netStatus.isOnline) {
    flushQueue().catch(() => {});
  }
  return { status: "queued" };
}

export async function submitVerseReview(
  verseId: number,
  rating: "got_it" | "partially" | "not_yet",
  sessionId?: string,
  responseMs?: number,
): Promise<void> {
  await enqueueReview("verse", {
    verse_id: verseId,
    rating,
    session_id: sessionId,
    response_ms: responseMs,
  }, generateUuid());
  if (netStatus.isOnline) {
    flushQueue().catch(() => {});
  }
}

// --- OCR / Textbook Scanner ---

export async function scanTextbookPages(imageUris: string[], preserveKnown: boolean = false): Promise<BatchUploadResult> {
  const formData = new FormData();
  for (const uri of imageUris) {
    const filename = uri.split("/").pop() || "page.jpg";
    const match = /\.(\w+)$/.exec(filename);
    const type = match ? `image/${match[1]}` : "image/jpeg";
    formData.append("files", { uri, name: filename, type } as any);
  }

  const url = `${BASE_URL}/api/ocr/scan-pages?preserve_known=${preserveKnown ? "true" : "false"}`;
  const res = await fetch(url, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "Unknown error");
    throw new Error(`API error ${res.status}: ${text}`);
  }
  return res.json();
}

export async function getBatchStatus(batchId: string): Promise<BatchUploadResult> {
  return fetchApi<BatchUploadResult>(`/api/ocr/batch/${batchId}`);
}

export async function getUploadHistory(): Promise<{ batches: BatchSummary[] }> {
  return fetchApi(`/api/ocr/uploads`);
}

export async function retryBatch(batchId: string, preserveKnown: boolean = false): Promise<BatchUploadResult> {
  const url = `/api/ocr/batch/${batchId}/retry?preserve_known=${preserveKnown ? "true" : "false"}`;
  return fetchApi<BatchUploadResult>(url, { method: "POST" });
}

export async function extractTextFromImage(imageUri: string): Promise<string> {
  const formData = new FormData();
  const filename = imageUri.split("/").pop() || "image.jpg";
  const match = /\.(\w+)$/.exec(filename);
  const type = match ? `image/${match[1]}` : "image/jpeg";
  formData.append("file", { uri: imageUri, name: filename, type } as any);

  const res = await fetch(`${BASE_URL}/api/ocr/extract-text`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "Unknown error");
    throw new Error(`API error ${res.status}: ${text}`);
  }
  const data = await res.json();
  return data.extracted_text;
}

// --- Snap-to-read ---

/** Photograph an Arabic page → faithful English translation + the top unknown
 *  words (glossed) ready to add. Corpus words reuse stored metadata; genuinely new
 *  forms are glossed server-side, so allow a generous recovery timeout. */
export async function snapDiscover(
  imageUri: string,
  count = 5
): Promise<SnapResult> {
  const formData = new FormData();
  const filename = imageUri.split("/").pop() || "snap.jpg";
  const match = /\.(\w+)$/.exec(filename);
  const type = match ? `image/${match[1]}` : "image/jpeg";
  formData.append("file", { uri: imageUri, name: filename, type } as any);

  const controller = new AbortController();
  // The backend makes two bounded 90s vision attempts for transient OCR/provider
  // failures. Keep the mobile request alive long enough for the recovery attempt.
  const timer = setTimeout(() => controller.abort(), 210000);
  try {
    const res = await fetch(`${BASE_URL}/api/discover/snap?count=${count}`, {
      method: "POST",
      body: formData,
      signal: controller.signal,
    });
    if (!res.ok) {
      const text = await res.text().catch(() => "Unknown error");
      throw new Error(`API error ${res.status}: ${text}`);
    }
    return res.json();
  } finally {
    clearTimeout(timer);
  }
}

/** Add one discovered word to Alif (new vocabulary starts as reading support). Idempotent:
 *  re-adding an existing word just re-introduces it (already_known=true). */
export async function getSnapHistory(): Promise<SnapHistoryItem[]> {
  const r = await fetchApi<{ snaps: SnapHistoryItem[] }>("/api/discover/snaps?limit=50");
  return r.snaps;
}

export async function getSnapPage(snapId: number): Promise<SnapResult> {
  return fetchApi<SnapResult>(`/api/discover/snaps/${snapId}`);
}

export async function getSnapPrematch(snapId: number): Promise<SnapPrematch> {
  return fetchApi<SnapPrematch>(`/api/discover/snaps/${snapId}/prematch`);
}

export async function lookupSnapWord(
  word: string,
  context: string
): Promise<DiscoverWord | null> {
  const r = await fetchApi<{ word: DiscoverWord | null }>("/api/discover/lookup", {
    method: "POST",
    body: JSON.stringify({ word, context }),
    timeoutMs: 60000,
  });
  return r.word;
}

// Second step of a lookup that matched a vocabulary entry: does the entry mean
// what the word means in this sentence? A widened gloss is written server-side.
export async function checkLookupSense(
  lemmaId: number,
  surface: string,
  context: string
): Promise<LookupSense> {
  return fetchApi<LookupSense>("/api/discover/lookup/sense", {
    method: "POST",
    body: JSON.stringify({ lemma_id: lemmaId, surface, context }),
    timeoutMs: 60000,
  });
}

export async function getAddChecks(): Promise<AddCheck[]> {
  const res = await fetchApi<{ items: AddCheck[] }>("/api/discover/add-checks");
  return res.items ?? [];
}

export async function resolveAddCheck(
  id: number,
  action: "swap" | "keep"
): Promise<AddCheckResolved> {
  return fetchApi<AddCheckResolved>(`/api/discover/add-checks/${id}`, {
    method: "POST",
    body: JSON.stringify({ action }),
  });
}

// `context` is where the learner met the word; the server keeps the sentence
// so the entry can be checked against real use.
export async function addDiscoveredWord(
  word: DiscoverWord,
  context?: { surface?: string | null; sentence?: string | null; snapId?: number | null },
  /** Gate, enrich and build the word card before replying (Snap's Enrich). */
  enrich = false,
): Promise<DiscoverAddResult> {
  return fetchApi(`/api/discover/add${enrich ? "?enrich=true" : ""}`, {
    method: "POST",
    body: JSON.stringify({
      lemma_ar_bare: word.lemma_ar_bare,
      lemma_ar: word.lemma_ar,
      gloss_en: word.gloss_en,
      pos: word.pos,
      transliteration: word.transliteration,
      register: word.register,
      dialect: word.dialect,
      source: "snap",
      surface: context?.surface ?? word.surface,
      context_ar: context?.sentence ?? word.example_ar,
      snap_id: context?.snapId ?? null,
      phrase: word.phrase ?? null,
    }),
    timeoutMs: enrich ? 180000 : 20000,
  });
}

/** Word lookup for the word card, skipping the cache (after Enrich wrote new data). */
export async function lookupReviewWordFresh(lemmaId: number): Promise<WordLookupResult> {
  const result = await fetchApi<WordLookupResult>(`/api/review/word-lookup/${lemmaId}`);
  cacheWordLookup(lemmaId, result).catch(() => {});
  return result;
}

/** Reasons a studied word was not recognised on a Snap page; [] withdraws them. */
export async function recordLookupMiss(payload: {
  lemmaId: number; surface: string; context: string; snapId: number | null; causes: WordFailureCause[];
}): Promise<{ opens_miss: boolean }> {
  return fetchApi("/api/discover/lookup/miss", {
    method: "POST",
    body: JSON.stringify({
      lemma_id: payload.lemmaId, surface: payload.surface, context: payload.context,
      snap_id: payload.snapId, causes: payload.causes,
    }),
    timeoutMs: 15000,
  });
}

// --- Pre-read ---

export async function createPreread(): Promise<PrereadSummary> {
  return fetchApi<PrereadSummary>("/api/preread", { method: "POST", timeoutMs: 20000 });
}

/** Upload one page photo to a pre-read batch (stored until it is read). */
export async function uploadPrereadPage(prereadId: number, imageUri: string): Promise<PrereadSummary> {
  const formData = new FormData();
  const filename = imageUri.split("/").pop() || "page.jpg";
  const match = /\.(\w+)$/.exec(filename);
  const type = match ? `image/${match[1]}` : "image/jpeg";
  formData.append("file", { uri: imageUri, name: filename, type } as any);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 120000);
  try {
    const res = await fetch(`${BASE_URL}/api/preread/${prereadId}/pages`, {
      method: "POST",
      body: formData,
      signal: controller.signal,
    });
    if (!res.ok) {
      const text = await res.text().catch(() => "Unknown error");
      throw new Error(`API error ${res.status}: ${text}`);
    }
    return res.json();
  } finally {
    clearTimeout(timer);
  }
}

export async function startPreread(prereadId: number): Promise<PrereadSummary> {
  return fetchApi<PrereadSummary>(`/api/preread/${prereadId}/start`, { method: "POST", timeoutMs: 20000 });
}

export async function getPreread(prereadId: number): Promise<PrereadDetail> {
  return fetchApi<PrereadDetail>(`/api/preread/${prereadId}`, { timeoutMs: 20000 });
}

export async function listPrereads(): Promise<PrereadSummary[]> {
  const r = await fetchApi<{ prereads: PrereadSummary[] }>("/api/preread?limit=20", { timeoutMs: 20000 });
  return r.prereads;
}

// --- Sentence info ---

export interface SentenceInfoWord {
  position: number;
  surface_form: string;
  lemma_id: number | null;
  gloss_en: string | null;
  is_target_word: boolean;
  knowledge_state: string | null;
  times_seen: number;
  times_correct: number;
  fsrs_difficulty: number | null;
  fsrs_stability: number | null;
  acquisition_box: number | null;
}

export interface SentenceInfoReview {
  reviewed_at: string | null;
  comprehension: string;
  review_mode: string | null;
  response_ms: number | null;
}

export interface SentenceInfo {
  sentence_id: number;
  created_at: string | null;
  source: string | null;
  difficulty_score: number | null;
  is_active: boolean;
  times_shown: number;
  target_lemma_id: number | null;
  last_reading_shown_at: string | null;
  last_reading_comprehension: string | null;
  last_listening_shown_at: string | null;
  last_listening_comprehension: string | null;
  reviews: SentenceInfoReview[];
  words: SentenceInfoWord[];
}

export async function getSentenceInfo(sentenceId: number): Promise<SentenceInfo> {
  return fetchApi<SentenceInfo>(`/api/sentences/${sentenceId}/info`);
}

export interface StoryInfoTargetLemma {
  lemma_id: number;
  lemma_ar: string;
  lemma_ar_bare: string;
  gloss_en: string | null;
  pos: string | null;
  knowledge_state: string | null;
  times_seen: number;
  times_correct: number;
  fsrs_due: string | null;
  occurrence_count: number;
  surface_forms: string[];
}

export interface StoryInfoSentence {
  sentence_id: number;
  created_at: string | null;
  source: string | null;
  is_active: boolean;
  times_shown: number;
  target_lemma_id: number | null;
  last_reading_shown_at: string | null;
  last_reading_comprehension: string | null;
  last_listening_shown_at: string | null;
  last_listening_comprehension: string | null;
}

export interface StoryInfo {
  story_id: number;
  title_ar: string | null;
  title_en: string | null;
  source: string | null;
  format_type: string | null;
  status: string | null;
  created_at: string | null;
  completed_at: string | null;
  readiness_pct: number | null;
  total_words: number;
  known_count: number;
  unknown_count: number;
  sentence_count: number;
  active_sentence_count: number;
  times_shown_total: number;
  last_shown_at: string | null;
  style_tag: string | null;
  authentic_source: string | null;
  hindawi: Record<string, unknown> | null;
  target_lemma_ids: number[];
  target_lemmas: StoryInfoTargetLemma[];
  sentences: StoryInfoSentence[];
}

export async function getStoryInfoForSentence(sentenceId: number): Promise<StoryInfo> {
  return fetchApi<StoryInfo>(`/api/sentences/${sentenceId}/story-info`);
}

// --- Word management ---

export async function postponeWord(lemmaId: number): Promise<{ lemma_id: number; state: string }> {
  return fetchApi(`/api/words/${lemmaId}/postpone`, { method: "POST" });
}

export async function suspendWord(
  lemmaId: number,
  payload?: { frequency_rank?: number | null; source?: string },
): Promise<{
  lemma_id: number;
  canonical_lemma_id?: number;
  state: string;
  previous_state?: string | null;
  already_suspended?: boolean;
  sentences_deactivated?: number;
}> {
  return fetchApi(`/api/words/${lemmaId}/suspend`, {
    method: "POST",
    body: payload ? JSON.stringify(payload) : undefined,
    headers: payload ? { "Content-Type": "application/json" } : undefined,
  });
}

export async function unsuspendWord(lemmaId: number): Promise<{ lemma_id: number; state: string }> {
  return fetchApi(`/api/words/${lemmaId}/unsuspend`, { method: "POST" });
}

// --- Content flags ---

export async function flagContent(data: {
  content_type: string;
  lemma_id?: number;
  sentence_id?: number;
}): Promise<{ flag_id: number; status: string }> {
  return fetchApi("/api/flags", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export async function getFlags(status?: string): Promise<any[]> {
  const params = status ? `?status=${status}` : "";
  return fetchApi(`/api/flags${params}`);
}

// --- Activity log ---

export interface ActivityEntry {
  id: number;
  event_type: string;
  summary: string;
  detail_json: any;
  created_at: string;
}

export async function getActivity(limit: number = 20): Promise<ActivityEntry[]> {
  return fetchApi<ActivityEntry[]>(`/api/activity?limit=${limit}`);
}

// --- Topic / Settings ---

export async function getTopicSettings(): Promise<TopicSettings> {
  return fetchApi<TopicSettings>("/api/settings/topic");
}

export async function setActiveTopic(domain: string): Promise<TopicSettings> {
  return fetchApi<TopicSettings>("/api/settings/topic", {
    method: "PUT",
    body: JSON.stringify({ domain }),
  });
}

export async function getAvailableTopics(): Promise<TopicInfo[]> {
  return fetchApi<TopicInfo[]>("/api/settings/topics");
}

export interface TashkeelSettings {
  mode: "always" | "fade" | "never";
  stability_threshold: number;
}

export async function getTashkeelSettings(): Promise<TashkeelSettings> {
  return fetchApi<TashkeelSettings>("/api/settings/tashkeel");
}

export async function updateTashkeelSettings(
  mode: string,
  stability_threshold: number
): Promise<TashkeelSettings> {
  return fetchApi<TashkeelSettings>("/api/settings/tashkeel", {
    method: "PUT",
    body: JSON.stringify({ mode, stability_threshold }),
  });
}

// --- Roots & Patterns (Explore) ---

export async function getRoots(): Promise<RootListItem[]> {
  return fetchApi<RootListItem[]>("/api/roots");
}

export async function getRootDetail(rootId: number): Promise<RootDetail> {
  return fetchApi<RootDetail>(`/api/roots/${rootId}`);
}

export async function searchRootByText(rootText: string): Promise<{ root_id: number; root: string } | null> {
  try {
    return await fetchApi<{ root_id: number; root: string }>(`/api/roots/search?q=${encodeURIComponent(rootText)}`);
  } catch {
    return null;
  }
}

export async function getPatterns(): Promise<PatternListItem[]> {
  return fetchApi<PatternListItem[]>("/api/patterns");
}

export async function getPatternDetail(wazn: string): Promise<PatternDetail> {
  return fetchApi<PatternDetail>(`/api/patterns/${encodeURIComponent(wazn)}`);
}

export async function getClips(): Promise<ClipCatalogue> {
  try {
    const catalogue = await fetchApi<ClipCatalogue>("/api/clips");
    cacheData("clips", catalogue).catch(() => {});
    return catalogue;
  } catch (e) {
    const cached = await getCachedData<ClipCatalogue>("clips");
    if (cached) return cached;
    throw e;
  }
}

export function clipVideoUrl(clipId: string): string {
  return `${BASE_URL}/api/clips/${clipId}/video`;
}

export async function recordClipEvent(clipId: string, event: ClipEvent): Promise<ClipProgress> {
  return fetchApi<ClipProgress>(`/api/clips/${clipId}/event`, {
    method: "POST",
    body: JSON.stringify(event),
  });
}

export async function getDialect(): Promise<DialectCatalogue> {
  try {
    const catalogue = await fetchApi<DialectCatalogue>("/api/dialect");
    cacheData("dialect", catalogue).catch(() => {});
    return catalogue;
  } catch (e) {
    const cached = await getCachedData<DialectCatalogue>("dialect");
    if (cached) return cached;
    throw e;
  }
}

export function dialectAudioUrl(sourceId: string): string {
  return `${BASE_URL}/api/dialect/audio/${sourceId}`;
}

export async function recordDialectEvent(
  lineId: string,
  event: DialectEvent,
): Promise<{ line_id: string; hard: boolean }> {
  return fetchApi(`/api/dialect/lines/${lineId}/event`, {
    method: "POST",
    body: JSON.stringify(event),
  });
}

// Pair teaching is distinct from FSRS reviews; cache lessons for offline practice.
export async function refreshConfusions(): Promise<import("./confusion-learning").ConfusionLibrary> {
  const { CONFUSION_LIBRARY_KEY } = await import("./confusion-learning");
  const storage = (await import("@react-native-async-storage/async-storage")).default;
  try {
    const data = await fetchApi<import("./confusion-learning").ConfusionLibrary>("/api/confusions/refresh", { method: "POST", timeoutMs: 12000 });
    await storage.setItem(CONFUSION_LIBRARY_KEY, JSON.stringify(data));
    return data;
  } catch (e) {
    const saved = await storage.getItem(CONFUSION_LIBRARY_KEY);
    if (saved) return { ...JSON.parse(saved), offline: true };
    throw e;
  }
}
export async function listConfusions(): Promise<import("./confusion-learning").ConfusionLibrary> {
  const data = await fetchApi<import("./confusion-learning").ConfusionLibrary>("/api/confusions");
  const { CONFUSION_LIBRARY_KEY } = await import("./confusion-learning");
  const storage = (await import("@react-native-async-storage/async-storage")).default;
  await storage.setItem(CONFUSION_LIBRARY_KEY, JSON.stringify(data));
  return data;
}
export async function prepareConfusion(id: number): Promise<import("./confusion-learning").ConfusionPair> {
  return fetchApi(`/api/confusions/${id}/prepare`, { method: "POST" });
}
export async function confirmConfusor(captureId: number, lemmaId: number | null) {
  return fetchApi(`/api/confusions/captures/${captureId}/confirm`, { method: "POST", body: JSON.stringify({ lemma_id: lemmaId }) });
}
export async function replaceConfusionMember(pairId: number, replaceLemmaId: number, withLemmaId: number): Promise<import("./confusion-learning").ConfusionLibrary & {pair_id: number}> {
  return fetchApi(`/api/confusions/${pairId}/replace`, { method: "POST", body: JSON.stringify({ replace_lemma_id: replaceLemmaId, with_lemma_id: withLemmaId }) });
}
export async function searchConfusors(q: string, failedLemmaId?: number, timeoutMs?: number): Promise<import("./confusion-learning").PairWord[]> {
  const failed = failedLemmaId ? `&failed_lemma_id=${failedLemmaId}` : "";
  return fetchApi(`/api/confusions/search?q=${encodeURIComponent(q)}${failed}`, timeoutMs ? { timeoutMs } : undefined);
}
export async function recordConfusionAttempt(pairId: number, payload: {client_attempt_id: string; session_id: string; question_index: number; chosen_lemma_id: number | null; assisted: boolean; misread?: boolean}, offline = false): Promise<{queued: boolean}> {
  // The misread mark resends the same answer; its queue entry needs its own id so syncing one does not drop the other.
  const queueId = payload.misread ? `${payload.client_attempt_id}-misread` : payload.client_attempt_id;
  if (offline) {
    const { enqueueReview } = await import("./sync-queue");
    await enqueueReview("confusion_attempt", { ...payload, pair_id: pairId }, queueId);
    return { queued: true };
  }
  try {
    await fetchApi(`/api/confusions/${pairId}/attempts`, { method: "POST", body: JSON.stringify(payload), timeoutMs: 8000 });
    return { queued: false };
  } catch (error) {
    if (error instanceof Error && /API error (400|404|409|422)/.test(error.message)) throw error;
    const { enqueueReview } = await import("./sync-queue");
    await enqueueReview("confusion_attempt", { ...payload, pair_id: pairId }, queueId);
    return { queued: true };
  }
}

// Listening Ladder: scheduling-inert listening practice (app/ladder.tsx).
export async function getLadderNext(exclude: number[] = [], limit = 5): Promise<import("./listening-ladder").LadderNext> {
  const q = [`limit=${limit}`, ...exclude.map(id => `exclude=${id}`)].join("&");
  const out = await fetchApi<import("./listening-ladder").LadderNext>(`/api/listening-ladder/next?${q}`);
  return { ...out, cards: out.cards.map(c => ({ ...c, audio_url: `${BASE_URL}${c.audio_url}` })) };
}

export async function submitLadderReview(review: import("./listening-ladder").LadderReview): Promise<{ theta: number }> {
  return fetchApi(`/api/listening-ladder/review`, { method: "POST", body: JSON.stringify(review) });
}

export async function getGrammarNext(
  category: import("./grammar-checks").GrammarCategory | null,
  exclude: number[] = [],
  limit = 10,
  options: { due?: boolean; grouped?: boolean } = {},
): Promise<{ items: import("./grammar-checks").GrammarItem[] }> {
  const q = [`limit=${limit}`, `grouped=${options.grouped ?? true}`, ...(options.due ? ["due=true"] : []), ...(category ? [`category=${category}`] : []), ...exclude.map(id => `exclude=${id}`)];
  return fetchApi(`/api/grammar-checks/next?${q.join("&")}`);
}

export async function getGrammarSummary(): Promise<import("./grammar-checks").GrammarSummary> {
  return fetchApi(`/api/grammar-checks/summary`);
}

export async function sendGrammarOp(op: import("./grammar-checks").GrammarOp): Promise<unknown> {
  return op.kind === "answer"
    ? fetchApi(`/api/grammar-checks/answer`, { method: "POST", body: JSON.stringify(op.answer) })
    : fetchApi(`/api/grammar-checks/answer/undo`, { method: "POST", body: JSON.stringify({ client_answer_id: op.client_answer_id }) });
}

export async function getLadderStats(): Promise<{ theta: number; reviews: number; today: number; by_ear_recent: number | null; items: number }> {
  return fetchApi(`/api/listening-ladder/stats`);
}
