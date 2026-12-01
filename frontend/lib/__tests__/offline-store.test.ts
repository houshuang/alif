import AsyncStorage from "@react-native-async-storage/async-storage";
import {
  markReviewed,
  unmarkReviewed,
  getCachedSession,
  cacheSessions,
  activateCachedSession,
  getActiveCachedSession,
  dropCachedSession,
  invalidateSessions,
  cacheData,
  getCachedData,
  saveStoryLookups,
  getStoryLookups,
  clearStoryLookups,
  cacheWordLookup,
  getCachedWordLookup,
  markIntroShown,
  getShownIntroLemmaIds,
  getReserveSession,
  countReserveCards,
} from "../offline-store";

const store = (AsyncStorage as any)._store;
const REVIEWED_KEY = "@alif/reviewed/v2";

beforeEach(async () => {
  for (const key of Object.keys(store)) delete store[key];
  jest.clearAllMocks();
});

describe("markReviewed / unmarkReviewed", () => {
  it("marks a sentence as reviewed", async () => {
    await markReviewed("sess-1", 10, 42, "reading");

    const raw = store[REVIEWED_KEY];
    const keys: string[] = JSON.parse(raw);
    expect(keys).toContain("reading:sentence:10");
    expect(keys).toContain("reading:10:42");
    expect(keys).toContain("sess-1:10:42");
  });

  it("marks a word-only card as reviewed", async () => {
    await markReviewed("sess-1", null, 42, "reading");

    const keys: string[] = JSON.parse(store[REVIEWED_KEY]);
    expect(keys).toContain("reading:word:42");
  });

  it("unmarks a reviewed sentence", async () => {
    await markReviewed("sess-1", 10, 42, "reading");
    await markReviewed("sess-1", 20, 43, "reading");

    await unmarkReviewed("sess-1", 10, 42, "reading");

    const keys: string[] = JSON.parse(store[REVIEWED_KEY]);
    expect(keys).not.toContain("reading:sentence:10");
    expect(keys).not.toContain("reading:10:42");
    expect(keys).not.toContain("sess-1:10:42");
    // Other entry still there
    expect(keys).toContain("reading:20:43");
  });

  it("unmark is idempotent", async () => {
    await markReviewed("sess-1", 10, 42, "reading");
    await unmarkReviewed("sess-1", 10, 42, "reading");
    await unmarkReviewed("sess-1", 10, 42, "reading");

    const keys: string[] = JSON.parse(store[REVIEWED_KEY]);
    expect(keys).not.toContain("reading:10:42");
  });

  it("unmark on empty reviewed set does not error", async () => {
    await unmarkReviewed("sess-1", 10, 42, "reading");
    const raw = store[REVIEWED_KEY];
    const keys: string[] = JSON.parse(raw);
    expect(keys).toEqual([]);
  });
});

describe("cacheSessions / getCachedSession", () => {
  const makeSession = (id: string, items: any[]) => ({
    session_id: id,
    items,
    total_due_words: items.length,
    covered_due_words: items.length,
    intro_candidates: [],
  });

  it("caches and retrieves a session", async () => {
    const session = makeSession("s-1", [
      { sentence_id: 1, primary_lemma_id: 10, words: [] },
    ]);
    await cacheSessions("reading", [session]);

    const result = await getCachedSession("reading");
    expect(result).not.toBeNull();
    expect(result!.session_id).toBe("s-1");
    expect(result!.items).toHaveLength(1);
  });

  it("filters out reviewed items from cached session", async () => {
    const session = makeSession("s-1", [
      { sentence_id: 1, primary_lemma_id: 10, words: [] },
      { sentence_id: 2, primary_lemma_id: 20, words: [] },
    ]);
    await cacheSessions("reading", [session]);

    await markReviewed("s-1", 1, 10, "reading");

    const result = await getCachedSession("reading");
    expect(result).not.toBeNull();
    expect(result!.items).toHaveLength(1);
    expect(result!.items[0].primary_lemma_id).toBe(20);
  });

  it("filters suspended maintenance passages from an existing cached session", async () => {
    const session = makeSession("s-1", [
      {
        card_type: "passage",
        sentence_id: 1,
        sentence_ids: [1, 2, 3],
        passage_sentences: [
          { sentence_id: 1 },
          { sentence_id: 2 },
          { sentence_id: 3 },
        ],
        primary_lemma_id: 10,
        words: [],
      },
      { card_type: "sentence", sentence_id: 4, primary_lemma_id: 20, words: [] },
    ]);
    await cacheSessions("reading", [session]);

    const result = await getCachedSession("reading");

    expect(result).not.toBeNull();
    expect(result!.items).toHaveLength(1);
    expect(result!.items[0].sentence_id).toBe(4);
  });

  it("filters a reviewed sentence even when a cached copy has a different primary lemma", async () => {
    const reviewedSession = makeSession("s-1", [
      { sentence_id: 1, primary_lemma_id: 10, words: [] },
    ]);
    const prefetchedSession = makeSession("s-2", [
      { sentence_id: 1, primary_lemma_id: 99, words: [] },
      { sentence_id: 2, primary_lemma_id: 20, words: [] },
    ]);
    await cacheSessions("reading", [reviewedSession, prefetchedSession]);

    await markReviewed("s-1", 1, 10, "reading");

    const result = await getCachedSession("reading");
    expect(result).not.toBeNull();
    expect(result!.session_id).toBe("s-2");
    expect(result!.items).toHaveLength(1);
    expect(result!.items[0].sentence_id).toBe(2);
  });

  it("filters a cached passage when any child sentence was already reviewed under another primary lemma", async () => {
    const reviewedSession = makeSession("s-1", [
      { sentence_id: 1, sentence_ids: [1, 2], primary_lemma_id: 10, words: [] },
    ]);
    const prefetchedSession = makeSession("s-2", [
      { sentence_id: 1, sentence_ids: [1, 2], primary_lemma_id: 99, words: [] },
      { sentence_id: 3, primary_lemma_id: 30, words: [] },
    ]);
    await cacheSessions("reading", [reviewedSession, prefetchedSession]);

    await markReviewed("s-1", 1, 10, "reading", [1, 2]);

    const result = await getCachedSession("reading");
    expect(result).not.toBeNull();
    expect(result!.items).toHaveLength(1);
    expect(result!.items[0].sentence_id).toBe(3);
  });

  it("skips depleted cached sessions when a minimum remaining count is requested", async () => {
    const depleted = makeSession("s-1", [
      { sentence_id: 1, primary_lemma_id: 10, words: [] },
      { sentence_id: 2, primary_lemma_id: 20, words: [] },
      { sentence_id: 3, primary_lemma_id: 30, words: [] },
    ]);
    const healthy = makeSession("s-2", [
      { sentence_id: 4, primary_lemma_id: 40, words: [] },
      { sentence_id: 5, primary_lemma_id: 50, words: [] },
      { sentence_id: 6, primary_lemma_id: 60, words: [] },
      { sentence_id: 7, primary_lemma_id: 70, words: [] },
      { sentence_id: 8, primary_lemma_id: 80, words: [] },
    ]);
    await cacheSessions("reading", [depleted, healthy]);
    await markReviewed("s-1", 1, 10, "reading");
    await markReviewed("s-1", 2, 20, "reading");

    const result = await getCachedSession("reading", false, 5);
    expect(result).not.toBeNull();
    expect(result!.session_id).toBe("s-2");
    expect(result!.items).toHaveLength(5);
  });

  it("drops a cached session by id", async () => {
    const first = makeSession("s-1", [
      { sentence_id: 1, primary_lemma_id: 10, words: [] },
    ]);
    const second = makeSession("s-2", [
      { sentence_id: 2, primary_lemma_id: 20, words: [] },
    ]);
    await cacheSessions("reading", [first, second]);

    await dropCachedSession("reading", "s-2");

    const result = await getCachedSession("reading");
    expect(result).not.toBeNull();
    expect(result!.session_id).toBe("s-1");
  });

  it("returns null when all items reviewed", async () => {
    const session = makeSession("s-1", [
      { sentence_id: 1, primary_lemma_id: 10, words: [] },
    ]);
    await cacheSessions("reading", [session]);
    await markReviewed("s-1", 1, 10, "reading");

    const result = await getCachedSession("reading");
    expect(result).toBeNull();
  });

  it("retains a complete 40-session flight download", async () => {
    for (let i = 1; i <= 40; i++) {
      await cacheSessions("reading", [makeSession(`flight-${i}`, [
        { sentence_id: i, primary_lemma_id: 1000 + i, words: [] },
      ])]);
    }

    const raw = JSON.parse(store["@alif/sessions/v2/reading"]);
    expect(raw).toHaveLength(40);
    expect(raw[0].session.session_id).toBe("flight-1");
    expect(raw[39].session.session_id).toBe("flight-40");
  });

  it("does not erase stale flight sessions when a later prefetch is cached", async () => {
    const now = Date.now();
    jest.spyOn(Date, "now").mockReturnValue(now);
    await cacheSessions("reading", [makeSession("flight-1", [
      { sentence_id: 1, primary_lemma_id: 10, words: [] },
    ])]);

    (Date.now as jest.Mock).mockReturnValue(now + 2 * 60 * 60 * 1000);
    await cacheSessions("reading", [makeSession("background-later", [
      { sentence_id: 2, primary_lemma_id: 20, words: [] },
    ])]);

    const raw = JSON.parse(store["@alif/sessions/v2/reading"]);
    expect(raw.map((entry: any) => entry.session.session_id)).toEqual([
      "flight-1",
      "background-later",
    ]);
    jest.restoreAllMocks();
  });

  it("filters out already-shown intros from cached session", async () => {
    const session = {
      ...makeSession("s-1", [
        { sentence_id: 1, primary_lemma_id: 10, words: [] },
      ]),
      experiment_intro_cards: [
        { lemma_id: 308, lemma_ar: "كَامِيرَا", gloss_en: "camera" },
        { lemma_id: 999, lemma_ar: "x", gloss_en: "y" },
      ],
    };
    await cacheSessions("reading", [session as any]);
    await markIntroShown(308);

    const result = await getCachedSession("reading");
    expect(result).not.toBeNull();
    const introIds = (result!.experiment_intro_cards ?? []).map((c: any) => c.lemma_id);
    expect(introIds).not.toContain(308);
    expect(introIds).toContain(999);
  });
});

describe("markIntroShown / getShownIntroLemmaIds", () => {
  it("persists across calls", async () => {
    await markIntroShown(42);
    await markIntroShown(7);
    const set = await getShownIntroLemmaIds();
    expect(set.has(42)).toBe(true);
    expect(set.has(7)).toBe(true);
  });

  it("expires entries older than 24h", async () => {
    // Hand-craft a stale entry
    const stale = Date.now() - 25 * 60 * 60 * 1000;
    (AsyncStorage as any)._store["@alif/shown-intros"] = JSON.stringify([
      [42, stale],
      [7, Date.now()],
    ]);
    const set = await getShownIntroLemmaIds();
    expect(set.has(42)).toBe(false);
    expect(set.has(7)).toBe(true);
  });
});

describe("invalidateSessions", () => {
  it("clears all cached data", async () => {
    await cacheData("words", [{ id: 1 }]);
    await cacheData("stats", { total: 10 });
    await markReviewed("s-1", 1, 10, "reading");

    await invalidateSessions();

    expect(await getCachedData("words")).toBeNull();
    expect(await getCachedData("stats")).toBeNull();
    // reviewed set also cleared
    expect(store[REVIEWED_KEY]).toBeUndefined();
  });
});

describe("story lookups", () => {
  it("saves and retrieves lookups", async () => {
    await saveStoryLookups(5, new Set([0, 3, 7]), new Set([10, 20]));

    const result = await getStoryLookups(5);
    expect(result).not.toBeNull();
    expect(result!.positions.has(3)).toBe(true);
    expect(result!.lemmaIds.has(20)).toBe(true);
  });

  it("returns null for uncached story", async () => {
    const result = await getStoryLookups(999);
    expect(result).toBeNull();
  });

  it("clears lookups", async () => {
    await saveStoryLookups(5, new Set([0]), new Set([10]));
    await clearStoryLookups(5);

    expect(await getStoryLookups(5)).toBeNull();
  });
});

describe("word lookup cache", () => {
  const lookup = {
    lemma_id: 42,
    lemma_ar: "كتاب",
    gloss_en: "book",
    root: "ك.ت.ب",
  } as any;

  it("caches and retrieves word lookups", async () => {
    await cacheWordLookup(42, lookup);
    const result = await getCachedWordLookup(42);

    expect(result).not.toBeNull();
    expect(result!.gloss_en).toBe("book");
  });

  it("returns null for uncached lookup", async () => {
    expect(await getCachedWordLookup(999)).toBeNull();
  });

  it("returns null for expired entries", async () => {
    const now = Date.now();
    jest.spyOn(Date, "now").mockReturnValue(now);
    await cacheWordLookup(42, lookup);

    // Advance past 24h TTL
    (Date.now as jest.Mock).mockReturnValue(now + 25 * 60 * 60 * 1000);
    const result = await getCachedWordLookup(42);
    expect(result).toBeNull();

    jest.restoreAllMocks();
  });

  it("returns stale entry when allowStale is true", async () => {
    const now = Date.now();
    jest.spyOn(Date, "now").mockReturnValue(now);
    await cacheWordLookup(42, lookup);

    // Advance past TTL
    (Date.now as jest.Mock).mockReturnValue(now + 25 * 60 * 60 * 1000);
    const result = await getCachedWordLookup(42, true);
    expect(result).not.toBeNull();
    expect(result!.gloss_en).toBe("book");

    jest.restoreAllMocks();
  });

  it("returns fresh entries within TTL", async () => {
    const now = Date.now();
    jest.spyOn(Date, "now").mockReturnValue(now);
    await cacheWordLookup(42, lookup);

    // Still within 24h
    (Date.now as jest.Mock).mockReturnValue(now + 12 * 60 * 60 * 1000);
    const result = await getCachedWordLookup(42);
    expect(result).not.toBeNull();
    expect(result!.gloss_en).toBe("book");

    jest.restoreAllMocks();
  });
});

describe("durable active review queue", () => {
  const session = (id: string, sid: number) => ({
    session_id: id, items: [{ sentence_id: sid, primary_lemma_id: sid, words: [] }] as any[],
    total_due_words: 1, covered_due_words: 1, intro_candidates: [],
  });
  it("resumes an old one-card tail ahead of a newer download", async () => {
    await activateCachedSession("reading", session("unfinished", 1));
    const entries = JSON.parse(store["@alif/sessions/v2/reading"]);
    entries[0].cached_at = Date.now() - 15 * 60 * 60 * 1000;
    store["@alif/sessions/v2/reading"] = JSON.stringify(entries);
    await cacheSessions("reading", [session("download", 2)]);
    expect((await getActiveCachedSession("reading"))?.session_id).toBe("unfinished");
    await markReviewed("unfinished", 1, 1, "reading");
    expect(await getActiveCachedSession("reading")).toBeNull();
  });
  it("protects the active queue when flight downloads overflow capacity", async () => {
    await activateCachedSession("reading", session("active", 1));
    await cacheSessions("reading", Array.from({length: 55}, (_, i) => session(`download-${i}`, i + 2)));
    expect((await getActiveCachedSession("reading"))?.session_id).toBe("active");
    expect(JSON.parse(store["@alif/sessions/v2/reading"])).toHaveLength(50);
  });
  it("dropping a tail clears its pointer without losing a concurrent download", async () => {
    await activateCachedSession("reading", session("done", 1));
    await Promise.all([dropCachedSession("reading", "done"), cacheSessions("reading", [session("next", 2)])]);
    expect(await getActiveCachedSession("reading")).toBeNull();
    expect((await getCachedSession("reading"))?.session_id).toBe("next");
    await activateCachedSession("reading", session("next", 2));
    await dropCachedSession("reading", "done");
    expect((await getActiveCachedSession("reading"))?.session_id).toBe("next");
    await invalidateSessions();
    expect(await getActiveCachedSession("reading")).toBeNull();
  });
});

describe("offline reserve cache", () => {
  const mk = (id: string, sid: number) => ({
    session_id: id,
    items: [{ sentence_id: sid, primary_lemma_id: sid, words: [] }],
    total_due_words: 1, covered_due_words: 1, intro_candidates: [],
  }) as any;

  it("is never evicted by ordinary downloads", async () => {
    await cacheSessions("reading", [mk("res", 1)], false, true);
    await cacheSessions("reading", Array.from({ length: 60 }, (_, i) => mk(`o${i}`, 100 + i)));
    const ids = JSON.parse(store["@alif/sessions/v2/reading"]).map((e: any) => e.session.session_id);
    expect(ids).toContain("res");
    expect(ids).toHaveLength(50);
  });

  it("is hidden from ordinary lookups but resumes as the active queue", async () => {
    await cacheSessions("reading", [mk("res", 1)], false, true);
    expect(await getCachedSession("reading", true)).toBeNull();
    const reserve = await getReserveSession("reading");
    expect(reserve?.session_id).toBe("res");
    await activateCachedSession("reading", reserve!);
    expect((await getActiveCachedSession("reading"))?.session_id).toBe("res");
    expect(await countReserveCards("reading", 60_000)).toBe(0);
  });

  it("counts only unreviewed cards", async () => {
    await cacheSessions("reading", [mk("a", 1), mk("b", 2)], false, true);
    expect(await countReserveCards("reading", 60_000)).toBe(2);
    await markReviewed("a", 1, 1, "reading");
    expect(await countReserveCards("reading", 60_000)).toBe(1);
  });
});
