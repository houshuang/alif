/**
 * Tests for API layer: sentence review, undo, word lookup, story actions,
 * word detail, learn mode, offline fallback, and caching behavior.
 */
import AsyncStorage from "@react-native-async-storage/async-storage";

// Must mock these before importing api
jest.mock("../sync-events", () => ({
  syncEvents: { emit: jest.fn(), on: jest.fn(), off: jest.fn() },
}));
jest.mock("../net-status", () => ({
  netStatus: { isOnline: true, start: jest.fn(), subscribe: jest.fn() },
}));

import {
  getWords,
  getWordDetail,
  getStats,
  getSentenceReviewSession,
  fetchFreshSession,
  prefetchSessions,
  topUpOfflineReserve,
  noteNetworkResult,
  OFFLINE_RESERVE_MAX_AGE_MS,
  submitSentenceReview,
  undoSentenceReview,
  lookupReviewWord,
  getStories,
  getStoryDetail,
  completeStory,
  lookupStoryWord,
  importStory,
  getNextWords,
  introduceWord,
  acknowledgeReintro,
  submitQuizResult,
  suspendWord,
  flagContent,
  BASE_URL,
} from "../api";
import { resetOfflineMemory } from "../offline-store";
import { storedJson, storedSessions } from "./offline-entries";

// --- fetch mock ---

const mockFetch = jest.fn();
(global as any).fetch = mockFetch;

function mockJsonResponse(data: unknown, status = 200) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(data),
    text: () => Promise.resolve(JSON.stringify(data)),
  });
}

function mockErrorResponse(status: number, body = "error") {
  return Promise.resolve({
    ok: false,
    status,
    json: () => Promise.resolve({ detail: body }),
    text: () => Promise.resolve(body),
  });
}

const store = (AsyncStorage as any)._store;
const REVIEWED_KEY = "@alif/reviewed/v2";
const SESSION_CACHE_KEY = "@alif/sessions/v2/reading";

beforeEach(() => {
  mockFetch.mockReset();
  for (const key of Object.keys(store)) delete store[key];
  jest.requireMock("../net-status").netStatus.isOnline = true;
  jest.clearAllMocks();
  noteNetworkResult(true);
  resetOfflineMemory();
});

// ============================================================
// Word list & detail
// ============================================================

describe("getWords", () => {
  it("maps raw API response to Word interface", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse([
        {
          lemma_id: 1,
          lemma_ar: "كِتَاب",
          gloss_en: "book",
          transliteration: "kitāb",
          root: "ك.ت.ب",
          pos: "noun",
          knowledge_state: "learning",
          times_seen: 5,
          times_correct: 3,
          last_reviewed: "2026-02-10T12:00:00Z",
          knowledge_score: 65,
          frequency_rank: 120,
          cefr_level: "A2",
          last_ratings: [3, 3, 1, 3, 3],
        },
      ])
    );

    const words = await getWords();
    expect(words).toHaveLength(1);
    expect(words[0].id).toBe(1);
    expect(words[0].arabic).toBe("كِتَاب");
    expect(words[0].english).toBe("book");
    expect(words[0].state).toBe("learning");
    expect(words[0].knowledge_score).toBe(65);
    expect(words[0].last_ratings).toEqual([3, 3, 1, 3, 3]);
  });

  it("caches words for offline use", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse([
        { lemma_id: 1, lemma_ar: "كتاب", gloss_en: "book", transliteration: "kitāb", root: null, pos: "noun", knowledge_state: "new", times_seen: 0, times_correct: 0, last_reviewed: null, knowledge_score: 0, frequency_rank: null, cefr_level: null },
      ])
    );

    await getWords();
    // Wait for async cache write
    await new Promise((r) => setTimeout(r, 10));

    expect(store["@alif/words"]).toBeDefined();
    const cached = JSON.parse(store["@alif/words"]);
    expect(cached).toHaveLength(1);
    expect(cached[0].arabic).toBe("كتاب");
  });

  it("returns cached words when API fails", async () => {
    // Pre-populate cache
    store["@alif/words"] = JSON.stringify([
      { id: 1, arabic: "كتاب", english: "book", state: "new", times_seen: 0, times_correct: 0, knowledge_score: 0 },
    ]);
    mockFetch.mockReturnValueOnce(Promise.reject(new Error("Network error")));

    const words = await getWords();
    expect(words).toHaveLength(1);
    expect(words[0].arabic).toBe("كتاب");
  });
});

describe("getWordDetail", () => {
  it("maps raw word detail with review history and sentence stats", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse({
        lemma_id: 42,
        lemma_ar: "وَلَد",
        gloss_en: "boy",
        transliteration: "walad",
        root: "و.ل.د",
        pos: "noun",
        knowledge_state: "known",
        times_seen: 12,
        times_correct: 10,
        last_reviewed: "2026-02-11T10:00:00Z",
        knowledge_score: 85,
        frequency_rank: 50,
        cefr_level: "A1",
        forms_json: { plural: "أَوْلَاد" },
        grammar_features: [
          { feature_key: "noun_gender", category: "gender", label_en: "Noun Gender", label_ar: "جنس" },
        ],
        root_family: [
          { id: 43, arabic: "وِلَادَة", english: "birth" },
        ],
        review_history: [
          { rating: 3, reviewed_at: "2026-02-10T12:00:00Z", credit_type: "primary", comprehension_signal: "understood", review_mode: "reading" },
        ],
        sentence_stats: [
          { sentence_id: 1, surface_forms: ["الوَلَدُ"], sentence_arabic: "الوَلَدُ يَقْرَأُ", sentence_english: "The boy reads", seen_count: 2, missed_count: 0, confused_count: 0, understood_count: 2, primary_count: 1, collateral_count: 1, accuracy_pct: 100 },
        ],
      })
    );

    const detail = await getWordDetail(42);
    expect(detail.id).toBe(42);
    expect(detail.state).toBe("known");
    expect(detail.forms_json).toEqual({ plural: "أَوْلَاد" });
    expect(detail.grammar_features).toHaveLength(1);
    expect(detail.grammar_features[0].feature_key).toBe("noun_gender");
    expect(detail.root_family).toHaveLength(1);
    expect(detail.review_history).toHaveLength(1);
    expect(detail.review_history[0].credit_type).toBe("primary");
    expect(detail.sentence_stats).toHaveLength(1);
    expect(detail.sentence_stats[0].accuracy_pct).toBe(100);
  });
});

// ============================================================
// Sentence review
// ============================================================

describe("submitSentenceReview", () => {
  it("enqueues review and marks as reviewed", async () => {
    // flushQueue calls fetch — mock it to succeed
    mockFetch.mockReturnValue(mockJsonResponse({ results: [] }));

    const result = await submitSentenceReview({
      sentence_id: 10,
      primary_lemma_id: 42,
      comprehension_signal: "understood",
      missed_lemma_ids: [],
      confused_lemma_ids: [],
      response_ms: 1500,
      reading_timing: { version: 1, elapsed_ms: 1000, exclusions: [] },
      lookup_count: 0,
      audio_play_count: 0,
      session_id: "sess-1",
      review_mode: "reading",
    });

    expect(result.clientReviewId).toBeTruthy();

    // Check review was enqueued
    const queueRaw = store["@alif/sync-queue"];
    const queue = JSON.parse(queueRaw);
    expect(queue.length).toBeGreaterThanOrEqual(1);
    const entry = queue.find((e: any) => e.payload.sentence_id === 10);
    expect(entry).toBeDefined();
    expect(entry.payload.reading_timing).toEqual({ version: 1, elapsed_ms: 1000, exclusions: [] });
    expect(entry.payload.lookup_count).toBe(0);
    expect(entry.payload.audio_play_count).toBe(0);
    expect(entry.payload.comprehension_signal).toBe("understood");

    // Check marked as reviewed
    const reviewed = await storedJson(REVIEWED_KEY);
    expect(reviewed.some((k: string) => k.includes("42"))).toBe(true);
  });

  it("includes missed and confused lemma ids in payload", async () => {
    mockFetch.mockReturnValue(mockJsonResponse({ results: [] }));

    await submitSentenceReview({
      sentence_id: 10,
      primary_lemma_id: 42,
      comprehension_signal: "partial",
      missed_lemma_ids: [43, 44],
      confused_lemma_ids: [45],
      confusion_candidate_lemma_ids: { 45: [50, 51] },
      response_ms: 2000,
      session_id: "sess-1",
      review_mode: "reading",
    });

    const queue = JSON.parse(store["@alif/sync-queue"]);
    const entry = queue.find((e: any) => e.payload.sentence_id === 10);
    expect(entry.payload.missed_lemma_ids).toEqual([43, 44]);
    expect(entry.payload.confused_lemma_ids).toEqual([45]);
    expect(entry.payload.confusion_candidate_lemma_ids).toEqual({ 45: [50, 51] });
  });

  it("preserves token-level tashkeel evidence in the offline queue", async () => {
    mockFetch.mockReturnValue(mockJsonResponse({ results: [] }));

    await submitSentenceReview({
      sentence_id: 10,
      primary_lemma_id: 42,
      comprehension_signal: "partial",
      missed_lemma_ids: [],
      confused_lemma_ids: [42],
      response_ms: 2000,
      session_id: "sess-evidence",
      review_mode: "reading",
      rating2_prompt_shown_sentence_word_ids: [501],
      failure_cause_prompt_shown_sentence_word_ids: [500, 501],
      word_evidence_protocol_version: 1,
      word_review_evidence: [{
        sentence_word_id: 501,
        rating: 2,
        surface_form: "كُتُب",
        rendered_front_form: "كتب",
        default_show_tashkeel: false,
        front_initial_tashkeel_visible: false,
        front_ever_tashkeel_visible: true,
        front_tashkeel_visible_at_answer: true,
        front_toggle_count: 1,
        answer_revealed: true,
        back_tashkeel_visible_at_rating: true,
        back_toggle_count: 0,
        failure_causes: ["unfamiliar_form", "missing_tashkeel"],
      }],
    });

    const queue = JSON.parse(store["@alif/sync-queue"]);
    const entry = queue.find((e: any) => e.payload.sentence_id === 10);
    expect(entry.payload.word_evidence_protocol_version).toBe(1);
    expect(entry.payload.rating2_prompt_shown_sentence_word_ids).toEqual([501]);
    expect(entry.payload.failure_cause_prompt_shown_sentence_word_ids).toEqual([
      500,
      501,
    ]);
    expect(entry.payload.word_review_evidence).toHaveLength(1);
    expect(entry.payload.word_review_evidence[0]).toMatchObject({
      sentence_word_id: 501,
      rendered_front_form: "كتب",
      failure_causes: ["unfamiliar_form", "missing_tashkeel"],
    });
  });

  it("accepts explicit client review id", async () => {
    mockFetch.mockReturnValue(mockJsonResponse({ results: [] }));

    const result = await submitSentenceReview(
      {
        sentence_id: 10,
        primary_lemma_id: 42,
        comprehension_signal: "understood",
        missed_lemma_ids: [],
        confused_lemma_ids: [],
        response_ms: 1000,
        session_id: "sess-1",
        review_mode: "reading",
      },
      "explicit-id-123"
    );

    expect(result.clientReviewId).toBe("explicit-id-123");
    const queue = JSON.parse(store["@alif/sync-queue"]);
    expect(queue[0].client_review_id).toBe("explicit-id-123");
  });
});

describe("undoSentenceReview", () => {
  it("removes from queue, unmarks reviewed, and calls backend", async () => {
    // Set up: submit a review first
    mockFetch.mockReturnValue(mockJsonResponse({ results: [] }));
    const { clientReviewId } = await submitSentenceReview({
      sentence_id: 10,
      primary_lemma_id: 42,
      comprehension_signal: "understood",
      missed_lemma_ids: [],
      confused_lemma_ids: [],
      response_ms: 1000,
      session_id: "sess-1",
      review_mode: "reading",
    });

    // Verify it's in the queue
    let queue = JSON.parse(store["@alif/sync-queue"]);
    expect(queue.some((e: any) => e.client_review_id === clientReviewId)).toBe(true);

    // Now undo
    mockFetch.mockReturnValueOnce(
      mockJsonResponse({ undone: true, reviews_removed: 2 })
    );
    await undoSentenceReview(clientReviewId, "sess-1", 10, 42, "reading");

    // Queue entry removed
    queue = JSON.parse(store["@alif/sync-queue"]);
    expect(queue.some((e: any) => e.client_review_id === clientReviewId)).toBe(false);

    // Reviewed mark removed
    const reviewed = await storedJson(REVIEWED_KEY);
    expect(reviewed.some((k: string) => k.includes("42"))).toBe(false);

    // Backend called
    const lastCall = mockFetch.mock.calls[mockFetch.mock.calls.length - 1];
    expect(lastCall[0]).toContain("/api/review/undo-sentence");
    const body = JSON.parse(lastCall[1].body);
    expect(body.client_review_id).toBe(clientReviewId);
  });

  it("handles backend failure gracefully", async () => {
    mockFetch.mockReturnValue(mockJsonResponse({ results: [] }));
    const { clientReviewId } = await submitSentenceReview({
      sentence_id: 10,
      primary_lemma_id: 42,
      comprehension_signal: "understood",
      missed_lemma_ids: [],
      confused_lemma_ids: [],
      response_ms: 1000,
      session_id: "sess-1",
      review_mode: "reading",
    });

    // Backend undo fails
    mockFetch.mockReturnValueOnce(mockErrorResponse(500, "Internal error"));

    // Should not throw
    await undoSentenceReview(clientReviewId, "sess-1", 10, 42, "reading");

    // Queue still cleaned up locally
    const queue = JSON.parse(store["@alif/sync-queue"]);
    expect(queue.some((e: any) => e.client_review_id === clientReviewId)).toBe(false);
  });
});

// ============================================================
// Session fetching + offline fallback
// ============================================================

describe("getSentenceReviewSession", () => {
  it("returns session from API and caches it", async () => {
    const sessionData = {
      session_id: "api-sess-1",
      items: [
        {
          sentence_id: 1,
          primary_lemma_id: 42,
          words: [{ lemma_id: 42, surface_form: "كتاب", gloss_en: "book" }],
        },
      ],
      total_due_words: 5,
      covered_due_words: 1,
      intro_candidates: [],
    };
    // Main session fetch
    mockFetch.mockReturnValueOnce(mockJsonResponse(sessionData));
    // Prefetch calls (an empty queue also ends the offline-reserve top-up)
    mockFetch.mockReturnValue(mockJsonResponse({ ...sessionData, items: [] }));

    const session = await getSentenceReviewSession("reading");
    expect(session.session_id).toBe("api-sess-1");
    expect(session.items).toHaveLength(1);
  });

  it("falls back to cache when API fails", async () => {
    // Pre-cache a session (getSentenceReviewSession checks cache first,
    // so with valid cached data the API is never called)
    const cached = {
      session_id: "cached-sess",
      items: [
        { sentence_id: 1, primary_lemma_id: 10, words: [] },
        { sentence_id: 2, primary_lemma_id: 20, words: [] },
        { sentence_id: 3, primary_lemma_id: 30, words: [] },
        { sentence_id: 4, primary_lemma_id: 40, words: [] },
        { sentence_id: 5, primary_lemma_id: 50, words: [] },
      ],
      total_due_words: 5,
      covered_due_words: 5,
      intro_candidates: [],
    };
    store[SESSION_CACHE_KEY] = JSON.stringify([{ session: cached, cached_at: Date.now() }]);

    const session = await getSentenceReviewSession("reading");
    expect(session.session_id).toBe("cached-sess");
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("serves Next Session from stale cache without a network call offline", async () => {
    const cached = {
      session_id: "flight-next",
      items: [{ sentence_id: 91, primary_lemma_id: 901, words: [] }],
      total_due_words: 1,
      covered_due_words: 1,
      intro_candidates: [],
    };
    store[SESSION_CACHE_KEY] = JSON.stringify([{
      session: cached,
      cached_at: Date.now() - 6 * 60 * 60 * 1000,
    }]);
    jest.requireMock("../net-status").netStatus.isOnline = false;

    const session = await fetchFreshSession("reading");

    expect(session.session_id).toBe("flight-next");
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("falls back to downloaded material when a nominally-online fetch fails", async () => {
    const cached = {
      session_id: "weak-signal-next",
      items: [{ sentence_id: 92, primary_lemma_id: 902, words: [] }],
      total_due_words: 1,
      covered_due_words: 1,
      intro_candidates: [],
    };
    store[SESSION_CACHE_KEY] = JSON.stringify([{
      session: cached,
      cached_at: Date.now() - 6 * 60 * 60 * 1000,
    }]);
    mockFetch.mockRejectedValueOnce(new Error("Network request failed"));

    const session = await fetchFreshSession("reading");

    expect(session.session_id).toBe("weak-signal-next");
    expect(mockFetch).toHaveBeenCalledTimes(1);
  });
});

// ============================================================
// Word lookup (review phase)
// ============================================================

describe("lookupReviewWord", () => {
  const lookupResponse = {
    lemma_id: 42,
    lemma_ar: "كِتَاب",
    gloss_en: "book",
    transliteration: "kitāb",
    root: "ك.ت.ب",
    root_meaning: "writing",
    root_id: 5,
    pos: "noun",
    forms_json: { plural: "كُتُب" },
    is_function_word: false,
    frequency_rank: 120,
    cefr_level: "A2",
    root_family: [
      { lemma_id: 43, lemma_ar: "مَكْتَبَة", gloss_en: "library", pos: "noun", state: "known" },
    ],
  };

  it("fetches word lookup from API", async () => {
    mockFetch.mockReturnValueOnce(mockJsonResponse(lookupResponse));

    const result = await lookupReviewWord(42);
    expect(result.lemma_id).toBe(42);
    expect(result.root).toBe("ك.ت.ب");
    expect(result.root_family).toHaveLength(1);
  });

  it("caches lookup for subsequent calls", async () => {
    mockFetch.mockReturnValueOnce(mockJsonResponse(lookupResponse));

    await lookupReviewWord(42);
    // Wait for cache write
    await new Promise((r) => setTimeout(r, 10));

    // Second call should use cache, not fetch
    mockFetch.mockClear();
    const result = await lookupReviewWord(42);
    expect(result.lemma_id).toBe(42);
    expect(mockFetch).not.toHaveBeenCalled();
  });
});

// ============================================================
// Story operations
// ============================================================

describe("getStories", () => {
  it("returns and caches story list", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse([
        { id: 1, title_ar: "قصة", title_en: "Story", status: "active", readiness_pct: 80 },
      ])
    );

    const stories = await getStories();
    expect(stories).toHaveLength(1);
    expect(stories[0].title_en).toBe("Story");

    await new Promise((r) => setTimeout(r, 10));
    expect(store["@alif/stories"]).toBeDefined();
  });
});

describe("getStoryDetail", () => {
  it("returns story with words", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse({
        id: 1,
        title_ar: "قصة صغيرة",
        title_en: "A Small Story",
        body_ar: "الولد قرأ الكتاب.",
        status: "active",
        words: [
          { position: 0, surface_form: "الولد", lemma_id: 42, gloss_en: "the boy", is_function_word: false },
          { position: 1, surface_form: "قرأ", lemma_id: 43, gloss_en: "read", is_function_word: false },
        ],
      })
    );

    const detail = await getStoryDetail(1);
    expect(detail.id).toBe(1);
    expect(detail.words).toHaveLength(2);
    expect(detail.words[0].surface_form).toBe("الولد");
  });
});

describe("story actions", () => {
  it("completeStory sends POST with looked-up lemmas", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse({ status: "completed", word_results: [] })
    );

    await completeStory(1, [42, 43], 5000);

    expect(mockFetch).toHaveBeenCalledTimes(1);
    const [url, opts] = mockFetch.mock.calls[0];
    expect(url).toBe(`${BASE_URL}/api/stories/1/complete`);
    expect(opts.method).toBe("POST");
    const body = JSON.parse(opts.body);
    expect(body.looked_up_lemma_ids).toEqual([42, 43]);
    expect(body.reading_time_ms).toBe(5000);
  });

  it("lookupStoryWord sends word position and lemma", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse({
        lemma_id: 42,
        surface_form: "الكتاب",
        gloss_en: "the book",
        root: "ك.ت.ب",
        pos: "noun",
      })
    );

    const result = await lookupStoryWord(1, 42, 3);
    expect(result.gloss_en).toBe("the book");

    const [, opts] = mockFetch.mock.calls[0];
    const body = JSON.parse(opts.body);
    expect(body.lemma_id).toBe(42);
    expect(body.position).toBe(3);
  });
});

describe("importStory", () => {
  it("sends arabic text and optional title", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse({
        id: 5,
        title_ar: "قصة",
        title_en: "My Story",
        body_ar: "الولد قرأ.",
        status: "active",
        words: [],
      })
    );

    const story = await importStory("الولد قرأ.", "My Story");
    expect(story.id).toBe(5);

    const [, opts] = mockFetch.mock.calls[0];
    const body = JSON.parse(opts.body);
    expect(body.arabic_text).toBe("الولد قرأ.");
    expect(body.title).toBe("My Story");
  });
});

// ============================================================
// Learn mode
// ============================================================

describe("getNextWords", () => {
  it("returns learn candidates with score breakdown", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse({
        words: [
          {
            lemma_id: 50,
            lemma_ar: "سيارة",
            lemma_ar_bare: "سيارة",
            gloss_en: "car",
            pos: "noun",
            transliteration: "sayyāra",
            frequency_rank: 85,
            cefr_level: "A2",
            root: "س.ي.ر",
            root_meaning: "to walk",
            root_id: 20,
            score: 0.82,
            score_breakdown: {
              frequency: 0.35,
              root_familiarity: 0.25,
              recency_bonus: 0.12,
              story_bonus: 0.10,
              known_siblings: 2,
              total_siblings: 5,
            },
          },
        ],
      })
    );

    const result = await getNextWords(5);
    expect(result.words).toHaveLength(1);
    expect(result.words[0].score).toBe(0.82);
    expect(result.words[0].score_breakdown.known_siblings).toBe(2);
    expect(result.words[0].frequency_rank).toBe(85);
  });
});

describe("introduceWord", () => {
  it("enqueues to sync queue and returns optimistic result", async () => {
    const result = await introduceWord(50);
    expect(result.lemma_id).toBe(50);
    expect(result.state).toBe("acquiring");

    // Verify it was enqueued in AsyncStorage
    const raw = await AsyncStorage.getItem("@alif/sync-queue");
    const queue = raw ? JSON.parse(raw) : [];
    const entry = queue.find((e: any) => e.type === "introduce_word" && e.payload.lemma_id === 50);
    expect(entry).toBeTruthy();
  });
});

describe("acknowledgeReintro", () => {
  it("queues Continue as an offline acknowledgement rather than a scored result", async () => {
    jest.requireMock("../net-status").netStatus.isOnline = false;

    const result = await acknowledgeReintro(50, "sess-1", "reintro-ack-1");

    expect(result).toEqual({
      status: "queued",
      result: "acknowledged",
      lemma_id: 50,
    });
    expect(mockFetch).not.toHaveBeenCalled();

    const raw = await AsyncStorage.getItem("@alif/sync-queue");
    const queue = raw ? JSON.parse(raw) : [];
    expect(queue).toContainEqual(expect.objectContaining({
      type: "reintro_result",
      client_review_id: "reintro-ack-1",
      payload: {
        lemma_id: 50,
        result: "acknowledged",
        session_id: "sess-1",
        client_review_id: "reintro-ack-1",
      },
    }));
  });
});

describe("submitQuizResult", () => {
  it("submits got_it=true", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse({ lemma_id: 50, new_state: "learning", next_due: "2026-02-12T00:00:00Z" })
    );

    const result = await submitQuizResult(50, true);
    expect(result.new_state).toBe("learning");

    const body = JSON.parse(mockFetch.mock.calls[0][1].body);
    expect(body.got_it).toBe(true);
  });

  it("submits got_it=false for missed", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse({ lemma_id: 50, new_state: "learning", next_due: "2026-02-11T12:00:00Z" })
    );

    await submitQuizResult(50, false);

    const body = JSON.parse(mockFetch.mock.calls[0][1].body);
    expect(body.got_it).toBe(false);
  });
});

// ============================================================
// Word management
// ============================================================

describe("suspendWord", () => {
  it("sends POST to suspend endpoint", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse({ lemma_id: 42, state: "suspended" })
    );

    const result = await suspendWord(42);
    expect(result.state).toBe("suspended");

    const [url, opts] = mockFetch.mock.calls[0];
    expect(url).toBe(`${BASE_URL}/api/words/42/suspend`);
    expect(opts.method).toBe("POST");
  });
});

describe("flagContent", () => {
  it("flags word gloss for review", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse({ flag_id: 1, status: "pending" })
    );

    const result = await flagContent({
      content_type: "word_gloss",
      lemma_id: 42,
    });
    expect(result.flag_id).toBe(1);

    const body = JSON.parse(mockFetch.mock.calls[0][1].body);
    expect(body.content_type).toBe("word_gloss");
    expect(body.lemma_id).toBe(42);
  });

  it("flags sentence for review", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse({ flag_id: 2, status: "pending" })
    );

    await flagContent({
      content_type: "sentence_arabic",
      sentence_id: 10,
    });

    const body = JSON.parse(mockFetch.mock.calls[0][1].body);
    expect(body.content_type).toBe("sentence_arabic");
    expect(body.sentence_id).toBe(10);
  });
});

// ============================================================
// Stats + offline fallback
// ============================================================

describe("getStats", () => {
  it("maps raw stats and caches", async () => {
    mockFetch.mockReturnValueOnce(
      mockJsonResponse({
        total_words: 500,
        known: 200,
        learning: 150,
        new: 150,
        due_today: 30,
        reviews_today: 15,
        total_reviews: 1200,
        lapsed: 10,
      })
    );

    const stats = await getStats();
    expect(stats.total_words).toBe(500);
    expect(stats.known_words).toBe(200);
    expect(stats.due_today).toBe(30);
    expect(stats.lapsed).toBe(10);
  });

  it("returns cached stats when API fails", async () => {
    store["@alif/stats"] = JSON.stringify({
      total_words: 100,
      known_words: 50,
      learning_words: 30,
      new_words: 20,
      due_today: 10,
      reviews_today: 5,
    });
    mockFetch.mockReturnValueOnce(Promise.reject(new Error("offline")));

    const stats = await getStats();
    expect(stats.total_words).toBe(100);
  });
});

describe("instant review and background preparation", () => {
  const cached = (id: string, sid: number) => ({
    session_id: id, items: [{ sentence_id: sid, primary_lemma_id: sid, words: [] }],
    total_due_words: 1, covered_due_words: 1, intro_candidates: [],
  });
  it("returns a 15-hour-old active tail while refresh remains unresolved", async () => {
    store[SESSION_CACHE_KEY] = JSON.stringify([
      { session: cached("active", 31), cached_at: Date.now() - 15 * 60 * 60 * 1000 },
      { session: cached("newer", 32), cached_at: Date.now() },
    ]);
    store["@alif/active-session/v1/reading"] = JSON.stringify("active");
    let finish!: (value: unknown) => void;
    mockFetch.mockImplementation(() => new Promise(resolve => { finish = resolve; }));
    const session = await getSentenceReviewSession("reading");
    expect(session.session_id).toBe("active");
    const pending = prefetchSessions("reading", true);
    await new Promise(resolve => setTimeout(resolve, 0));
    finish(await mockJsonResponse({ ...cached("prepared", 33), items: [] }));
    await pending;
    expect(JSON.parse(store["@alif/active-session/v1/reading"])).toBe("active");
  });
  it("deduplicates preparations and excludes the visible sentence", async () => {
    store[SESSION_CACHE_KEY] = JSON.stringify([{session: cached("visible", 41), cached_at: Date.now()}]);
    let finish!: (value: unknown) => void;
    mockFetch.mockReturnValue(mockJsonResponse({ ...cached("empty", 0), items: [] }));
    mockFetch.mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }));
    const first = prefetchSessions("reading", true);
    expect(prefetchSessions("reading", true)).toBe(first);
    await new Promise(resolve => setTimeout(resolve, 0));
    expect(mockFetch).toHaveBeenCalledTimes(1);
    expect(mockFetch.mock.calls[0][0]).toContain("prefetch=true");
    expect(mockFetch.mock.calls[0][0]).toContain("exclude=41");
    finish(await mockJsonResponse(cached("prepared", 42)));
    await first;
    expect((await storedSessions()).some((e: any) => e.session.session_id === "prepared")).toBe(true);
  });
  it("times out a stalled preload and releases its single-flight slot", async () => {
    jest.useFakeTimers();
    try {
      mockFetch.mockImplementation((_url, options) => new Promise((_resolve, reject) => {
        options.signal.addEventListener("abort", () => reject(new Error("aborted")));
      }));
      const pending = prefetchSessions("quiz", true);
      await jest.advanceTimersByTimeAsync(12_000);
      await pending;
      mockFetch.mockReturnValueOnce(mockJsonResponse(cached("after-timeout", 61)));
      mockFetch.mockReturnValue(mockJsonResponse({ ...cached("empty", 0), items: [] }));
      await prefetchSessions("quiz", true);
      // The preload only: the offline reserve is never filled during practice.
      expect(mockFetch).toHaveBeenCalledTimes(2);
    } finally { jest.useRealTimers(); }
  });
  it("retries failed preparations without damaging saved content", async () => {
    store[SESSION_CACHE_KEY] = JSON.stringify([{session: cached("saved", 51), cached_at: Date.now()}]);
    mockFetch.mockRejectedValueOnce(new Error("Connection lost"));
    await prefetchSessions("reading", true);
    expect((await storedSessions())[0].session.session_id).toBe("saved");
    mockFetch.mockReturnValueOnce(mockJsonResponse(cached("retry", 52)));
    mockFetch.mockReturnValue(mockJsonResponse({ ...cached("empty", 0), items: [] }));
    await prefetchSessions("reading", true);
    // Failed attempt and retry; the offline reserve is never filled during practice.
    expect(mockFetch).toHaveBeenCalledTimes(2);
  });
});

describe("offline reserve", () => {
  let nextId = 1000;
  const batch = (id: string, n = 10) => ({
    session_id: id,
    items: Array.from({ length: n }, () => {
      const sid = nextId++;
      return { sentence_id: sid, primary_lemma_id: sid, words: [] };
    }),
    total_due_words: n, covered_due_words: n, intro_candidates: [],
  });
  const entries = () => storedSessions();

  it("downloads queues until at least 30 reserve cards are cached", async () => {
    let k = 0;
    mockFetch.mockImplementation((url: string) =>
      url.includes("/next-sentences") ? mockJsonResponse(batch(`r${k++}`)) : mockJsonResponse({}));
    const fetched = await topUpOfflineReserve("reading");
    expect(fetched).toBe(3);
    expect((await entries()).filter((e: any) => e.reserve)).toHaveLength(3);
    const urls = mockFetch.mock.calls.map(c => c[0]).filter((u: string) => u.includes("/next-sentences"));
    expect(urls.every((u: string) => u.includes("prefetch=true"))).toBe(true);
    // Later downloads exclude sentences already cached.
    expect(urls[2]).toContain("exclude=");
    expect(await topUpOfflineReserve("reading")).toBe(0);
  });

  it("keeps old reserve until a replacement is downloaded", async () => {
    const old = Date.now() - OFFLINE_RESERVE_MAX_AGE_MS - 1000;
    store[SESSION_CACHE_KEY] = JSON.stringify(
      ["o1", "o2", "o3"].map(id => ({ session: batch(id), cached_at: old, reserve: true })));
    mockFetch.mockRejectedValue(new Error("Network request failed"));
    await topUpOfflineReserve("reading");
    expect((await entries()).map((e: any) => e.session.session_id)).toEqual(["o1", "o2", "o3"]);

    let k = 0;
    mockFetch.mockImplementation((url: string) =>
      url.includes("/next-sentences") ? mockJsonResponse(batch(`n${k++}`)) : mockJsonResponse({}));
    await topUpOfflineReserve("reading");
    expect((await entries()).map((e: any) => e.session.session_id)).toEqual(["n0", "n1", "n2"]);
  });

  it("online, an empty ordinary cache goes to the server, not the reserve", async () => {
    store[SESSION_CACHE_KEY] = JSON.stringify([{ session: batch("reserve"), cached_at: Date.now(), reserve: true }]);
    mockFetch.mockImplementation((url: string) =>
      url.includes("/next-sentences") ? mockJsonResponse(batch("server")) : mockJsonResponse({}));
    expect((await getSentenceReviewSession("reading")).session_id).toBe("server");
  });

  it("offline, the reserve is served when no ordinary queue is left", async () => {
    store[SESSION_CACHE_KEY] = JSON.stringify([{ session: batch("reserve"), cached_at: Date.now() - 10 * 60 * 60 * 1000, reserve: true }]);
    jest.requireMock("../net-status").netStatus.isOnline = false;
    expect((await getSentenceReviewSession("reading")).session_id).toBe("reserve");
    expect((await fetchFreshSession("reading")).session_id).toBe("reserve");
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("a dead connection that NetInfo calls online falls back to the reserve", async () => {
    store[SESSION_CACHE_KEY] = JSON.stringify([{ session: batch("reserve"), cached_at: Date.now(), reserve: true }]);
    mockFetch.mockRejectedValue(new Error("Network request failed"));
    expect((await getSentenceReviewSession("reading")).session_id).toBe("reserve");
    expect((await fetchFreshSession("reading")).session_id).toBe("reserve");
  });

  it("an ordinary downloaded queue is still preferred over the reserve offline", async () => {
    store[SESSION_CACHE_KEY] = JSON.stringify([
      { session: batch("ordinary"), cached_at: Date.now() - 60 * 60 * 1000 },
      { session: batch("reserve"), cached_at: Date.now(), reserve: true },
    ]);
    jest.requireMock("../net-status").netStatus.isOnline = false;
    expect((await getSentenceReviewSession("reading")).session_id).toBe("ordinary");
  });
});
