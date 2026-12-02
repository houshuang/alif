import AsyncStorage from "@react-native-async-storage/async-storage";
import type {
  SentenceReviewSession,
  ReviewMode,
  StoryListItem,
  StoryDetail,
  WordLookupResult,
  GrammarLesson,
} from "./types";

const LEGACY_SESSION_CACHE_VERSION = 2;
const WORD_LOOKUP_TTL_MS = 24 * 60 * 60 * 1000; // 24 hours
// Saved word details older than this are deleted; younger stale ones still
// serve a tap when the server cannot be reached.
const WORD_LOOKUP_KEEP_MS = 7 * 24 * 60 * 60 * 1000;
const MAX_WORD_LOOKUPS = 800;
// Mirror the backend's temporary delivery suspension so sessions downloaded
// before the switch cannot keep surfacing maintenance-passage cards offline.
const MAINTENANCE_PASSAGE_REVIEW_ENABLED = false;

// Storage layout (v3, 2026-12-02). Everything the review screen reads on a
// card or a tap is held in memory; storage is written behind, in small
// records. One large JSON value per cache (every downloaded queue in one key,
// every word lookup in another) was decoded and rewritten on the UI thread on
// every save and every tap, and AsyncStorage runs its operations one at a
// time, so taps and card changes waited behind multi-megabyte writes.
const KEYS = {
  grammarLesson: (key: string) => `@alif/grammar-lesson/v1/${key}`,
  activeSession: (mode: ReviewMode) => `@alif/active-session/v1/${mode}`,
  sessionIndex: (mode: ReviewMode) => `@alif/sessions/v3/${mode}`,
  sessionBody: (sessionId: string) => `${SESSION_BODY_PREFIX}${sessionId}`,
  sessions: (mode: ReviewMode) => `@alif/sessions/v${LEGACY_SESSION_CACHE_VERSION}/${mode}`,
  legacySessions: (mode: ReviewMode) => `@alif/sessions/${mode}`,
  reviewed: `@alif/reviewed/v2`,
  legacyReviewed: "@alif/reviewed",
  shownIntros: "@alif/shown-intros",
  words: "@alif/words",
  stats: "@alif/stats",
  analytics: "@alif/analytics",
  "book-frequency": "@alif/book-frequency",
  clips: "@alif/clips",
  dialect: "@alif/dialect-catalogue",
  storyLookups: (storyId: number) => `@alif/story-lookups/${storyId}`,
  stories: "@alif/stories",
  storyDetail: (id: number) => `@alif/story-detail/${id}`,
  wordLookupIndex: "@alif/word-lookups/v6",
  wordLookup: (lemmaId: number | string) => `${WORD_LOOKUP_PREFIX}${lemmaId}`,
  wordLookupsV5: "@alif/word-lookups/v5",
  wordLookupsLegacy: "@alif/word-lookups",
  lastSessionWords: "@alif/last-session-words",
};
const SESSION_BODY_PREFIX = "@alif/session/v3/";
const WORD_LOOKUP_PREFIX = "@alif/word-lookup/v6/";

// 24h: short enough that the server's Category 2 rescue card (7-day cooldown)
// can re-fire when we want it to; long enough to cover any plausible session
// resume window after the app is suspended/remounted.
const SHOWN_INTRO_TTL_MS = 24 * 60 * 60 * 1000;

// Ordinary queues: the one being practised, the one downloaded ahead, and a
// little slack. The offline reserve and the "Download for Offline" queues are
// kept separately and are never evicted by ordinary downloads.
const MAX_ORDINARY_SESSIONS = 4;
// "Download for Offline" queues (pinned) are not replaced every few hours like
// the automatic reserve; they go once used up or after a week.
const PINNED_MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;
const SESSION_STALENESS_MS = 30 * 60 * 1000; // 30 minutes

// --- Write-behind persistence --------------------------------------------
// Callers change memory and return; the value is serialized once, shortly
// afterwards, however many changes arrived meanwhile.

const WRITE_DELAY_MS = 400;
type PendingWrite = () => unknown; // undefined = remove the key
const pendingWrites = new Map<string, PendingWrite>();
let writeTimer: ReturnType<typeof setTimeout> | null = null;
let writeChain: Promise<void> = Promise.resolve();

function scheduleWrite(key: string, value: PendingWrite, soon: boolean = false): void {
  pendingWrites.set(key, value);
  if (soon) {
    // Small values that must survive a crash (reviewed marks): next tick.
    if (writeTimer != null) clearTimeout(writeTimer);
    writeTimer = setTimeout(() => {
      writeTimer = null;
      void flushOfflineWrites();
    }, 0);
  } else if (writeTimer == null) {
    writeTimer = setTimeout(() => {
      writeTimer = null;
      void flushOfflineWrites();
    }, WRITE_DELAY_MS);
  }
}

/** Write every pending change now (app going to the background, tests). */
export function flushOfflineWrites(): Promise<void> {
  if (writeTimer != null) {
    clearTimeout(writeTimer);
    writeTimer = null;
  }
  const batch = Array.from(pendingWrites.entries());
  pendingWrites.clear();
  writeChain = writeChain.then(async () => {
    if (batch.length === 0) return;
    const sets: [string, string][] = [];
    const removes: string[] = [];
    for (const [key, value] of batch) {
      const v = value();
      if (v === undefined) removes.push(key);
      else sets.push([key, JSON.stringify(v)]);
    }
    try {
      if (sets.length > 0) await AsyncStorage.multiSet(sets);
      if (removes.length > 0) await AsyncStorage.multiRemove(removes);
    } catch (e) {
      console.warn("offline-store write failed:", e);
      // Retry what was not superseded meanwhile, on the next flush.
      for (const [key, value] of batch) {
        if (!pendingWrites.has(key)) scheduleWrite(key, value);
      }
    }
  });
  return writeChain;
}

// --- Downloaded review queues ----------------------------------------------

/** What the session index needs to know about one card without its body. */
type ItemKey = [sentenceIds: (number | null)[], primaryLemmaId: number];

interface SessionMeta {
  id: string;
  cached_at: number; // Date.now() timestamp
  // Offline reserve and "Download for Offline" queues. Served only when no
  // ordinary queue is left and the server is unreachable.
  reserve?: boolean;
  // A "Download for Offline" queue: exempt from the reserve's 3-hour replacement.
  pinned?: boolean;
  items: ItemKey[];
}

interface ModeCache {
  metas: SessionMeta[]; // oldest first
  bodies: Map<string, SentenceReviewSession>;
}

interface LegacySessionEntry {
  session: SentenceReviewSession;
  cached_at: number;
  reserve?: boolean;
}

const modeCaches = new Map<ReviewMode, Promise<ModeCache>>();
const activeIds = new Map<ReviewMode, Promise<string | null>>();

function filterSession(session: SentenceReviewSession): SentenceReviewSession {
  if (MAINTENANCE_PASSAGE_REVIEW_ENABLED) return session;
  return {
    ...session,
    items: session.items.filter((sessionItem) =>
      sessionItem.card_type !== "passage"
      && (sessionItem.passage_sentences?.length ?? 0) <= 1
      && (sessionItem.sentence_ids?.length ?? 0) <= 1
    ),
  };
}

export type SessionStore = boolean | "pinned"; // false ordinary, true reserve

function metaFor(session: SentenceReviewSession, cachedAt: number, reserve: SessionStore): SessionMeta {
  const meta: SessionMeta = {
    id: session.session_id,
    cached_at: cachedAt,
    items: session.items.map((item) => [itemSentenceIds(item), item.primary_lemma_id]),
  };
  if (reserve) meta.reserve = true;
  if (reserve === "pinned") meta.pinned = true;
  return meta;
}

function persistIndex(mode: ReviewMode, cache: ModeCache): void {
  scheduleWrite(KEYS.sessionIndex(mode), () => cache.metas);
}

function loadModeCache(mode: ReviewMode): Promise<ModeCache> {
  let pending = modeCaches.get(mode);
  if (!pending) {
    pending = readModeCache(mode);
    modeCaches.set(mode, pending);
  }
  return pending;
}

async function readModeCache(mode: ReviewMode): Promise<ModeCache> {
  const metas = await getJson<SessionMeta[]>(KEYS.sessionIndex(mode));
  if (metas) return { metas, bodies: new Map() };
  return migrateLegacySessions(mode);
}

/** One-time move from the single-value v2 cache to an index plus one record per queue. */
async function migrateLegacySessions(mode: ReviewMode): Promise<ModeCache> {
  const cache: ModeCache = { metas: [], bodies: new Map() };
  const raw = await getJson<LegacySessionEntry[] | SentenceReviewSession[]>(KEYS.sessions(mode));
  if (!raw || raw.length === 0) return cache;
  const activeId = await getActiveId(mode);
  const entries: LegacySessionEntry[] = raw.map((item: any) =>
    item.session ? item : { session: item, cached_at: 0 });
  for (const entry of entries) {
    const session = filterSession(entry.session);
    cache.metas.push(metaFor(session, entry.cached_at, !!entry.reserve));
    cache.bodies.set(session.session_id, session);
  }
  // The old cache held "Download for Offline" queues as ordinary ones (up to
  // 50). Keep the queues beyond the new ordinary cap as pinned offline
  // material rather than delete a download made for a flight.
  const ordinary = cache.metas.filter((m) => !m.reserve && m.id !== activeId);
  const now = Date.now();
  for (const meta of ordinary.slice(0, Math.max(0, ordinary.length - MAX_ORDINARY_SESSIONS + 1))) {
    if (now - meta.cached_at <= PINNED_MAX_AGE_MS) {
      meta.reserve = true;
      meta.pinned = true;
    }
  }
  evictOrdinary(cache, activeId);
  for (const meta of cache.metas) {
    const body = cache.bodies.get(meta.id);
    scheduleWrite(KEYS.sessionBody(meta.id), () => body);
  }
  persistIndex(mode, cache);
  scheduleWrite(KEYS.sessions(mode), () => undefined);
  return cache;
}

/** Keep the active queue, the reserve and the newest few ordinary queues. */
function evictOrdinary(cache: ModeCache, activeId: string | null): string[] {
  const ordinary = cache.metas.filter((m) => !m.reserve && m.id !== activeId);
  const evicted = ordinary.slice(0, Math.max(0, ordinary.length - MAX_ORDINARY_SESSIONS + 1))
    .map((m) => m.id);
  if (evicted.length === 0) return [];
  const gone = new Set(evicted);
  cache.metas = cache.metas.filter((m) => !gone.has(m.id));
  for (const id of evicted) cache.bodies.delete(id);
  return evicted;
}

async function loadBody(mode: ReviewMode, cache: ModeCache, meta: SessionMeta): Promise<SentenceReviewSession | null> {
  const loaded = cache.bodies.get(meta.id);
  if (loaded) return loaded;
  const body = await getJson<SentenceReviewSession>(KEYS.sessionBody(meta.id));
  if (!body) {
    // Index and record disagree (a failed write): forget the queue.
    cache.metas = cache.metas.filter((m) => m.id !== meta.id);
    persistIndex(mode, cache);
    return null;
  }
  const session = filterSession(body);
  cache.bodies.set(meta.id, session);
  return session;
}

function getActiveId(mode: ReviewMode): Promise<string | null> {
  let pending = activeIds.get(mode);
  if (!pending) {
    pending = getJson<string>(KEYS.activeSession(mode));
    activeIds.set(mode, pending);
  }
  return pending;
}

function setActiveId(mode: ReviewMode, id: string | null): void {
  activeIds.set(mode, Promise.resolve(id));
  scheduleWrite(KEYS.activeSession(mode), () => id ?? undefined);
}

function itemReviewed(
  mode: ReviewMode,
  sessionId: string,
  [sentenceIds, primaryLemmaId]: ItemKey,
  reviewed: Set<string>,
): boolean {
  return sentenceIds.some((sentenceId) =>
    (sentenceId != null && reviewed.has(sentenceReviewKey(mode, sentenceId)))
    || reviewed.has(reviewKey(mode, sentenceId, primaryLemmaId))
    || reviewed.has(legacyReviewKey(sessionId, sentenceId, primaryLemmaId)));
}

function remainingCount(mode: ReviewMode, meta: SessionMeta, reviewed: Set<string>): number {
  let n = 0;
  for (const key of meta.items) if (!itemReviewed(mode, meta.id, key, reviewed)) n++;
  return n;
}

function remainingItems(
  mode: ReviewMode,
  session: SentenceReviewSession,
  reviewed: Set<string>,
) {
  return session.items.filter((item) =>
    !itemReviewed(mode, session.session_id, [itemSentenceIds(item), item.primary_lemma_id], reviewed));
}

function reviewKey(
  mode: ReviewMode,
  sentenceId: number | null,
  lemmaId: number
): string {
  return `${mode}:${sentenceId ?? "word"}:${lemmaId}`;
}

/**
 * A displayed sentence is the review unit regardless of which due lemma made
 * the selector choose it. Prefetched sessions can contain the same sentence
 * with a different primary_lemma_id, so a lemma-scoped key alone lets an
 * already-reviewed sentence leak back out of the cache.
 *
 * Word-only quiz cards still need the lemma-scoped reviewKey above because
 * they have no sentence identity.
 */
function sentenceReviewKey(
  mode: ReviewMode,
  sentenceId: number
): string {
  return `${mode}:sentence:${sentenceId}`;
}

function legacyReviewKey(
  sessionId: string,
  sentenceId: number | null,
  lemmaId: number
): string {
  return `${sessionId}:${sentenceId}:${lemmaId}`;
}

function itemSentenceIds(item: {
  sentence_id: number | null;
  sentence_ids?: number[];
  passage_sentences?: { sentence_id: number }[];
}): (number | null)[] {
  const ids = item.sentence_ids?.length
    ? item.sentence_ids
    : item.passage_sentences?.map((s) => s.sentence_id);
  return ids?.length ? ids : [item.sentence_id];
}

async function getJson<T>(key: string): Promise<T | null> {
  const raw = await AsyncStorage.getItem(key);
  if (!raw) return null;
  try { return JSON.parse(raw); } catch { return null; }
}

async function setJson(key: string, value: unknown): Promise<void> {
  await AsyncStorage.setItem(key, JSON.stringify(value));
}

export async function cacheSessions(
  mode: ReviewMode,
  sessions: SentenceReviewSession[],
  activate: boolean = false,
  reserve: SessionStore = false,
): Promise<void> {
  const cache = await loadModeCache(mode);
  const existingIds = new Set(cache.metas.map((m) => m.id));
  const now = Date.now();
  for (const raw of sessions) {
    if (existingIds.has(raw.session_id)) continue;
    const session = filterSession(raw);
    cache.metas.push(metaFor(session, now, reserve));
    cache.bodies.set(session.session_id, session);
    scheduleWrite(KEYS.sessionBody(session.session_id), () => session);
  }
  if (activate && sessions[0]) setActiveId(mode, sessions[0].session_id);
  // Staleness controls whether an ONLINE load may consume a session; it must
  // not erase durable offline material, so only the count bounds the cache.
  for (const id of evictOrdinary(cache, await getActiveId(mode))) {
    scheduleWrite(KEYS.sessionBody(id), () => undefined);
  }
  persistIndex(mode, cache);
}

export async function getCachedSession(
  mode: ReviewMode,
  allowStale: boolean = false,
  minRemaining: number = 1,
  sessionId?: string,
  reserveOnly: boolean = false,
): Promise<SentenceReviewSession | null> {
  const cache = await loadModeCache(mode);
  const reviewed = await loadReviewed();
  const now = Date.now();

  // Prefer the newest cached session. Older partial sessions are often
  // abandoned tails after the user manually wrapped up.
  for (const meta of [...cache.metas].reverse()) {
    if (sessionId && meta.id !== sessionId) continue;
    if (!sessionId && !!meta.reserve !== reserveOnly) continue;
    // Skip stale sessions (> 30 min old) unless explicitly allowed (e.g. offline)
    if (!allowStale && meta.cached_at > 0 && now - meta.cached_at > SESSION_STALENESS_MS) {
      continue;
    }
    if (remainingCount(mode, meta, reviewed) < minRemaining) continue;

    const session = await loadBody(mode, cache, meta);
    if (!session) continue;
    const remaining = remainingItems(mode, session, reviewed);
    if (remaining.length >= minRemaining) {
      // Strip intros the user already dismissed (24h window). Otherwise a
      // session resumed after iOS suspend/restart will replay them.
      const shownIntros = await getShownIntroLemmaIds();
      const filteredIntros = (session.experiment_intro_cards ?? []).filter(
        (c) => !shownIntros.has(c.lemma_id),
      );
      return {
        ...session,
        items: remaining,
        experiment_intro_cards: filteredIntros,
      };
    }
  }
  // All sessions exhausted — prune stale reviewed keys in background
  pruneReviewedSet().catch(() => {});
  return null;
}

/** The offline reserve, used only when no ordinary queue is cached and the server is unreachable. */
export async function getReserveSession(mode: ReviewMode): Promise<SentenceReviewSession | null> {
  return getCachedSession(mode, true, 1, undefined, true);
}

/**
 * Unreviewed reserve cards younger than maxAgeMs, excluding the active queue
 * (a reserve queue that is being practised no longer counts as reserve).
 */
export async function countReserveCards(mode: ReviewMode, maxAgeMs: number): Promise<number> {
  const cache = await loadModeCache(mode);
  const activeId = await getActiveId(mode);
  const reviewed = await loadReviewed();
  const now = Date.now();
  let count = 0;
  for (const meta of cache.metas) {
    if (!meta.reserve || meta.id === activeId) continue;
    if (now - meta.cached_at > (meta.pinned ? PINNED_MAX_AGE_MS : maxAgeMs)) continue;
    count += remainingCount(mode, meta, reviewed);
  }
  return count;
}

/** Drop reserve queues that are used up or older than maxAgeMs (pinned: a week); never the active queue. */
export async function pruneReserve(mode: ReviewMode, maxAgeMs: number): Promise<void> {
  const cache = await loadModeCache(mode);
  const activeId = await getActiveId(mode);
  const reviewed = await loadReviewed();
  const now = Date.now();
  const dropped = cache.metas.filter((m) =>
    m.reserve
    && m.id !== activeId
    && (now - m.cached_at > (m.pinned ? PINNED_MAX_AGE_MS : maxAgeMs)
      || remainingCount(mode, m, reviewed) === 0)
  );
  if (dropped.length === 0) return;
  const gone = new Set(dropped.map((m) => m.id));
  cache.metas = cache.metas.filter((m) => !gone.has(m.id));
  for (const id of gone) {
    cache.bodies.delete(id);
    scheduleWrite(KEYS.sessionBody(id), () => undefined);
  }
  persistIndex(mode, cache);
}

// A durable pointer distinguishes the learner's queue from speculative downloads.
// Keep the original session identity; reviewed tracking supplies the remaining tail.
export async function getActiveCachedSession(mode: ReviewMode): Promise<SentenceReviewSession | null> {
  const id = await getActiveId(mode);
  return id ? getCachedSession(mode, true, 1, id) : null;
}

export async function activateCachedSession(mode: ReviewMode, session: SentenceReviewSession): Promise<void> {
  await cacheSessions(mode, [session], true);
}

export async function dropCachedSession(
  mode: ReviewMode,
  sessionId: string,
): Promise<void> {
  const cache = await loadModeCache(mode);
  cache.metas = cache.metas.filter((m) => m.id !== sessionId);
  cache.bodies.delete(sessionId);
  scheduleWrite(KEYS.sessionBody(sessionId), () => undefined);
  persistIndex(mode, cache);
  if (await getActiveId(mode) === sessionId) setActiveId(mode, null);
}

/**
 * Sentence ids in downloaded queues, so a new download brings different
 * sentences. Ordinary downloads skip only ordinary queues: the reserve is not
 * being practised, so its sentences should not push better ones out.
 */
export async function getCachedSentenceIds(
  mode: ReviewMode,
  includeReserve: boolean = true,
): Promise<Set<number>> {
  const cache = await loadModeCache(mode);
  const ids = new Set<number>();
  for (const meta of cache.metas) {
    if (meta.reserve && !includeReserve) continue;
    for (const [sentenceIds] of meta.items) {
      for (const sentenceId of sentenceIds) {
        if (sentenceId != null) ids.add(sentenceId);
      }
    }
  }
  return ids;
}

// --- Reviewed cards ----------------------------------------------------------

let reviewedCache: Promise<Set<string>> | null = null;

function loadReviewed(): Promise<Set<string>> {
  if (!reviewedCache) {
    reviewedCache = getJson<string[]>(KEYS.reviewed).then((arr) => new Set(arr ?? []));
  }
  return reviewedCache;
}

function persistReviewed(reviewed: Set<string>): void {
  // The review itself is already in the upload queue; if this mark were lost
  // in a crash the card would come back and be reviewed twice.
  scheduleWrite(KEYS.reviewed, () => Array.from(reviewed), true);
}

export async function markReviewed(
  sessionId: string,
  sentenceId: number | null,
  lemmaId: number,
  mode: ReviewMode = "reading",
  sentenceIds?: number[]
): Promise<void> {
  const reviewed = await loadReviewed();
  const ids = sentenceIds?.length ? sentenceIds : [sentenceId];
  for (const id of ids) {
    if (id != null) reviewed.add(sentenceReviewKey(mode, id));
    reviewed.add(reviewKey(mode, id, lemmaId));
    reviewed.add(legacyReviewKey(sessionId, id, lemmaId));
  }
  persistReviewed(reviewed);
}

// --- Shown intro tracking -----------------------------------------------
// Persisted across app restarts so cached sessions don't re-fire intros the
// user already dismissed. Bug (2026-05-06): a useRef-only dedup reset on
// component remount; iOS app suspend/restore looked like a fresh mount, and
// AsyncStorage replayed the cached session which still had intros for already-
// acked lemmas. Server filters once `experiment_intro_shown_at` is set, but
// only on FRESH responses — cached responses bypass that filter entirely.

let shownIntroCache: Promise<Map<number, number>> | null = null;

function loadShownIntroMap(): Promise<Map<number, number>> {
  if (!shownIntroCache) {
    shownIntroCache = getJson<[number, number][]>(KEYS.shownIntros)
      .then((raw) => new Map(raw ?? []));
  }
  return shownIntroCache;
}

export async function markIntroShown(lemmaId: number): Promise<void> {
  const map = await loadShownIntroMap();
  map.set(lemmaId, Date.now());
  scheduleWrite(KEYS.shownIntros, () => {
    const cutoff = Date.now() - SHOWN_INTRO_TTL_MS;
    return Array.from(map.entries()).filter(([, ts]) => ts >= cutoff);
  });
}

export async function getShownIntroLemmaIds(): Promise<Set<number>> {
  const map = await loadShownIntroMap();
  const cutoff = Date.now() - SHOWN_INTRO_TTL_MS;
  const ids = new Set<number>();
  for (const [lid, ts] of map) if (ts >= cutoff) ids.add(lid);
  return ids;
}

export async function unmarkReviewed(
  sessionId: string,
  sentenceId: number | null,
  lemmaId: number,
  mode: ReviewMode = "reading",
  sentenceIds?: number[]
): Promise<void> {
  const reviewed = await loadReviewed();
  const ids = sentenceIds?.length ? sentenceIds : [sentenceId];
  for (const id of ids) {
    if (id != null) reviewed.delete(sentenceReviewKey(mode, id));
    reviewed.delete(reviewKey(mode, id, lemmaId));
    reviewed.delete(legacyReviewKey(sessionId, id, lemmaId));
  }
  persistReviewed(reviewed);
}

const REVIEWED_MAX_SIZE = 1000;

export async function pruneReviewedSet(): Promise<void> {
  const reviewed = await loadReviewed();
  if (reviewed.size <= REVIEWED_MAX_SIZE) return;

  // Collect all valid keys from cached sessions across all modes
  const validKeys = new Set<string>();
  for (const mode of ["reading", "listening", "quiz"] as ReviewMode[]) {
    const cache = await loadModeCache(mode);
    for (const meta of cache.metas) {
      for (const [sentenceIds, primaryLemmaId] of meta.items) {
        for (const sentenceId of sentenceIds) {
          if (sentenceId != null) {
            validKeys.add(sentenceReviewKey(mode, sentenceId));
          }
          validKeys.add(reviewKey(mode, sentenceId, primaryLemmaId));
          validKeys.add(legacyReviewKey(meta.id, sentenceId, primaryLemmaId));
        }
      }
    }
  }

  // Keep only keys that match cached sessions (same Set, so pending readers agree)
  for (const k of Array.from(reviewed)) {
    if (!validKeys.has(k)) reviewed.delete(k);
  }
  persistReviewed(reviewed);
}

/** Forget everything held in memory (tests, and after clearing storage). */
export function resetOfflineMemory(): void {
  if (writeTimer != null) clearTimeout(writeTimer);
  writeTimer = null;
  pendingWrites.clear();
  modeCaches.clear();
  activeIds.clear();
  reviewedCache = null;
  shownIntroCache = null;
  wordLookupMemory.clear();
  wordLookupIndexCache = null;
}

export async function invalidateSessions(): Promise<void> {
  await flushOfflineWrites();
  const allKeys = await AsyncStorage.getAllKeys();
  // Memory is dropped only after storage is empty, so nothing re-reads the old index.
  await AsyncStorage.multiRemove([
    ...allKeys.filter((k) => k.startsWith(SESSION_BODY_PREFIX) || k.startsWith(WORD_LOOKUP_PREFIX)),
    KEYS.activeSession("reading"),
    KEYS.activeSession("listening"),
    KEYS.activeSession("quiz"),
    KEYS.sessionIndex("reading"),
    KEYS.sessionIndex("listening"),
    KEYS.sessionIndex("quiz"),
    KEYS.sessions("reading"),
    KEYS.sessions("listening"),
    KEYS.sessions("quiz"),
    KEYS.legacySessions("reading"),
    KEYS.legacySessions("listening"),
    KEYS.legacySessions("quiz"),
    KEYS.reviewed,
    KEYS.legacyReviewed,
    KEYS.words,
    KEYS.stats,
    KEYS.analytics,
    KEYS.wordLookupIndex,
    KEYS.wordLookupsV5,
    KEYS.wordLookupsLegacy,
  ]);
  resetOfflineMemory();
}

export async function invalidateDataCaches(): Promise<void> {
  await AsyncStorage.multiRemove([
    KEYS.words,
    KEYS.stats,
    KEYS.analytics,
    KEYS["book-frequency"],
  ]);
}

export async function cacheData(
  type: "words" | "stats" | "analytics" | "book-frequency" | "clips" | "dialect",
  data: unknown
): Promise<void> {
  await setJson(KEYS[type], data);
}

export async function getCachedData<T>(
  type: "words" | "stats" | "analytics" | "book-frequency" | "clips" | "dialect"
): Promise<T | null> {
  return getJson<T>(KEYS[type]);
}

interface StoryLookupState {
  positions: number[];
  lemmaIds: number[];
}

export async function saveStoryLookups(
  storyId: number,
  positions: Set<number>,
  lemmaIds: Set<number>,
): Promise<void> {
  await setJson(KEYS.storyLookups(storyId), {
    positions: Array.from(positions),
    lemmaIds: Array.from(lemmaIds),
  });
}

export async function getStoryLookups(
  storyId: number,
): Promise<{ positions: Set<number>; lemmaIds: Set<number> } | null> {
  const data = await getJson<StoryLookupState>(KEYS.storyLookups(storyId));
  if (!data) return null;
  return {
    positions: new Set(data.positions),
    lemmaIds: new Set(data.lemmaIds),
  };
}

export async function clearStoryLookups(storyId: number): Promise<void> {
  await AsyncStorage.removeItem(KEYS.storyLookups(storyId));
}

// --- Story list cache ---

export async function cacheStories(items: StoryListItem[]): Promise<void> {
  await setJson(KEYS.stories, items);
}

export async function getCachedStories(): Promise<StoryListItem[] | null> {
  return getJson<StoryListItem[]>(KEYS.stories);
}

// --- Story detail cache ---

export async function cacheStoryDetail(story: StoryDetail): Promise<void> {
  await setJson(KEYS.storyDetail(story.id), story);
}

export async function getCachedStoryDetail(id: number): Promise<StoryDetail | null> {
  return getJson<StoryDetail>(KEYS.storyDetail(id));
}

export async function updateCachedStoryStatus(id: number, status: string): Promise<void> {
  const story = await getCachedStoryDetail(id);
  if (story) {
    story.status = status as StoryDetail["status"];
    await cacheStoryDetail(story);
  }
  const stories = await getCachedStories();
  if (stories) {
    const idx = stories.findIndex((s) => s.id === id);
    if (idx >= 0) {
      stories[idx] = { ...stories[idx], status: status as StoryListItem["status"] };
      await cacheStories(stories);
    }
  }
}

// --- Word lookup cache (one record per word, memory first) ---
// A tap reads memory; a word not yet in memory costs one small read. The
// index ({lemma_id: cached_at}) bounds the cache and lets old records go.

interface CachedWordLookupEntry {
  data: WordLookupResult;
  cached_at: number;
}

const wordLookupMemory = new Map<number, CachedWordLookupEntry>();
let wordLookupIndexCache: Promise<Map<number, number>> | null = null;

function loadWordLookupIndex(): Promise<Map<number, number>> {
  if (!wordLookupIndexCache) {
    wordLookupIndexCache = (async () => {
      const raw = await getJson<Record<string, number>>(KEYS.wordLookupIndex);
      const index = new Map<number, number>();
      for (const [id, at] of Object.entries(raw ?? {})) index.set(Number(id), at);
      if (!raw) {
        // One-time move from the single-value v5 cache: the newest week, up to the cap.
        const old = await getJson<Record<string, CachedWordLookupEntry>>(KEYS.wordLookupsV5);
        const cutoff = Date.now() - WORD_LOOKUP_KEEP_MS;
        const keep = Object.entries(old ?? {})
          .filter(([, e]) => e?.cached_at >= cutoff && e.data)
          .sort((a, b) => b[1].cached_at - a[1].cached_at)
          .slice(0, MAX_WORD_LOOKUPS);
        for (const [id, entry] of keep) {
          index.set(Number(id), entry.cached_at);
          wordLookupMemory.set(Number(id), entry);
          scheduleWrite(KEYS.wordLookup(id), () => entry);
        }
        scheduleWrite(KEYS.wordLookupIndex, () => Object.fromEntries(index));
        scheduleWrite(KEYS.wordLookupsV5, () => undefined);
        scheduleWrite(KEYS.wordLookupsLegacy, () => undefined);
      }
      return index;
    })();
  }
  return wordLookupIndexCache;
}

function storeWordLookups(index: Map<number, number>, lookups: [number, WordLookupResult][]): void {
  const now = Date.now();
  for (const [lemmaId, data] of lookups) {
    const entry = { data, cached_at: now };
    wordLookupMemory.set(lemmaId, entry);
    index.set(lemmaId, now);
    scheduleWrite(KEYS.wordLookup(lemmaId), () => entry);
  }
  // Drop the oldest beyond the age and count limits.
  const cutoff = now - WORD_LOOKUP_KEEP_MS;
  const byAge = Array.from(index.entries()).sort((a, b) => a[1] - b[1]);
  const excess = byAge.length - MAX_WORD_LOOKUPS;
  byAge.forEach(([id, at], i) => {
    if (at < cutoff || i < excess) {
      index.delete(id);
      wordLookupMemory.delete(id);
      scheduleWrite(KEYS.wordLookup(id), () => undefined);
    }
  });
  scheduleWrite(KEYS.wordLookupIndex, () => Object.fromEntries(index));
}

export async function cacheWordLookup(lemmaId: number, data: WordLookupResult): Promise<void> {
  storeWordLookups(await loadWordLookupIndex(), [[lemmaId, data]]);
}

export async function cacheWordLookupBatch(lookups: Record<number, WordLookupResult>): Promise<void> {
  storeWordLookups(
    await loadWordLookupIndex(),
    Object.entries(lookups).map(([id, data]) => [Number(id), data]),
  );
}

/** Whether the word has a saved lookup younger than the TTL (no record read). */
export async function hasFreshWordLookup(lemmaId: number): Promise<boolean> {
  const at = (await loadWordLookupIndex()).get(lemmaId);
  return at !== undefined && Date.now() - at <= WORD_LOOKUP_TTL_MS;
}

export async function getCachedWordLookup(
  lemmaId: number,
  allowStale: boolean = false,
): Promise<WordLookupResult | null> {
  let entry = wordLookupMemory.get(lemmaId);
  if (!entry) {
    const index = await loadWordLookupIndex();
    if (!index.has(lemmaId)) return null;
    // Loading the index may have just moved this entry into memory.
    entry = wordLookupMemory.get(lemmaId)
      ?? (await getJson<CachedWordLookupEntry>(KEYS.wordLookup(lemmaId))) ?? undefined;
    if (!entry) return null;
    wordLookupMemory.set(lemmaId, entry);
  }
  if (!allowStale && Date.now() - entry.cached_at > WORD_LOOKUP_TTL_MS) {
    return null;
  }
  return entry.data;
}

// --- Last session words (for recap) ---

interface LastSessionWordEntry {
  lemma_id: number;
  rating: number;
  reviewed_at: string;
}

export async function saveLastSessionWord(lemmaId: number, rating: number): Promise<void> {
  const entries = (await getJson<LastSessionWordEntry[]>(KEYS.lastSessionWords)) ?? [];
  entries.push({ lemma_id: lemmaId, rating, reviewed_at: new Date().toISOString() });
  await setJson(KEYS.lastSessionWords, entries);
}

export async function getLastSessionWords(): Promise<LastSessionWordEntry[]> {
  return (await getJson<LastSessionWordEntry[]>(KEYS.lastSessionWords)) ?? [];
}

export async function clearLastSessionWords(): Promise<void> {
  await AsyncStorage.removeItem(KEYS.lastSessionWords);
}

// Lessons are optional startup support: use disk now, refresh for the next queue.
export async function getCachedGrammarLesson(key: string): Promise<GrammarLesson | null> {
  return getJson<GrammarLesson>(KEYS.grammarLesson(key));
}
export async function cacheGrammarLesson(key: string, lesson: GrammarLesson): Promise<void> {
  await setJson(KEYS.grammarLesson(key), lesson);
}
