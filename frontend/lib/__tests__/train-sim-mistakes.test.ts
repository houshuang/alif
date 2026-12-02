/**
 * Train ride with mistakes, on a simulated clock. Mirrors the review screen:
 * misses queue same-day quick checks (real lib/review/retest.ts rules), the
 * screen fetches a due check between cards and stays blank while it loads,
 * batches roll over at their end, and preloads run in the background.
 */
import AsyncStorage from "@react-native-async-storage/async-storage";

jest.mock("../sync-events", () => ({
  syncEvents: { emit: jest.fn(), on: jest.fn(), off: jest.fn() },
}));
jest.mock("../net-status", () => {
  const g = global as any;
  g.__simNet ??= { isOnline: true, start: () => {}, subscribe: () => () => {} };
  return { netStatus: g.__simNet };
});
(global as any).__simNet ??= { isOnline: true, start: () => {}, subscribe: () => () => {} };
const net = () => (global as any).__simNet;
const store = (AsyncStorage as any)._store;

const CARD_MS = 25_000;
const ONLINE_MS = 10 * 60_000;
const LOSS_MS = 30 * 60_000;
const IOS_REQUEST_TIMEOUT_MS = 60_000; // URLSession default when the app sets none
const MISS_RATE = 0.3;

// --- fake server -----------------------------------------------------------
let signal: "up" | "off" | "dead" = "up";
let nextSentence = 1, nextSession = 1;
const received = new Set<string>();

function ok(data: unknown) {
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(data), text: () => Promise.resolve("") });
}
(global as any).fetch = jest.fn((url: string, init?: any) => {
  if (signal === "off") return Promise.reject(new Error("Network request failed"));
  if (signal === "dead") {
    // Connected, nothing comes back: ends only on abort or the OS timeout.
    return new Promise((_res, rej) => {
      const t = setTimeout(() => rej(new Error("timed out")), IOS_REQUEST_TIMEOUT_MS);
      init?.signal?.addEventListener("abort", () => { clearTimeout(t); rej(new Error("aborted")); });
    });
  }
  if (url.includes("/api/review/next-sentences")) {
    const items = Array.from({ length: 10 }, () => {
      const id = nextSentence++;
      return { sentence_id: id, primary_lemma_id: id, words: [] };
    });
    return ok({ session_id: `s${nextSession++}`, items, total_due_words: 10, covered_due_words: 10, intro_candidates: [] });
  }
  if (url.includes("/api/review/wrap-up")) {
    const body = JSON.parse(init.body);
    return ok({ cards: body.missed_lemma_ids.map((id: number) => ({ lemma_id: id })) });
  }
  if (url.includes("/api/review/sync")) {
    const body = JSON.parse(init.body);
    return ok({ results: body.reviews.map((r: any) => {
      const dup = received.has(r.client_review_id);
      received.add(r.client_review_id);
      return { client_review_id: r.client_review_id, status: dup ? "duplicate" : "ok" };
    }) });
  }
  return ok({});
});

function setSignal(s: typeof signal) {
  signal = s;
  net().isOnline = s !== "off";
}

/** Await a promise on the fake clock; returns how long it took. */
async function timed(p: Promise<any>): Promise<{ value?: any; error?: unknown; ms: number }> {
  let done = false, value: any, error: unknown;
  p.then(v => { value = v; done = true; }, e => { error = e; done = true; });
  await jest.advanceTimersByTimeAsync(0);
  let ms = 0;
  while (!done) {
    await jest.advanceTimersByTimeAsync(250);
    ms += 250;
    if (ms > 10 * 60_000) throw new Error("operation never finished");
  }
  return { value, error, ms };
}

function rng(seed: number) {
  return () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
}

interface RideResult {
  cardsAfterLoss: number; checksAfterLoss: number; blankSecondsAfterLoss: number;
  longestBlankSeconds: number; ranOut: boolean; practised: number;
}

async function ride(kind: "off" | "dead", newScreen: boolean, seed: number): Promise<RideResult> {
  let result!: RideResult;
  await jest.isolateModulesAsync(async () => {
    const api = require("../api");
    const os = require("../offline-store");
    const sq = require("../sync-queue");
    const { pickReadyRetest } = require("../review/retest");
    const rand = rng(seed);
    const start = Date.now();
    const lost = () => Date.now() - start >= ONLINE_MS;
    let retests: { lemmaId: number; failedAtMs: number; cardsSince: number }[] = [];
    let lastCheckAt = 0;
    let practised = 0, cardsAfterLoss = 0, checksAfterLoss = 0, blank = 0, longest = 0, ranOut = false;

    const wait = (ms: number) => { if (lost()) { blank += ms; longest = Math.max(longest, ms); } };
    const answer = async (ss: any, sentenceId: number, lemmaId: number, missed: boolean) => {
      await timed(api.submitSentenceReview({
        sentence_id: sentenceId, primary_lemma_id: lemmaId, session_id: ss.session_id, review_mode: "reading",
        comprehension_signal: missed ? "partial" : "understood", missed_lemma_ids: missed ? [lemmaId] : [],
      }));
      practised++;
      if (lost()) cardsAfterLoss++;
      await jest.advanceTimersByTimeAsync(CARD_MS);
    };
    // maybeFireCheckpoint: the new screen skips the fetch while offline.
    const maybeCheck = async (ss: any) => {
      if (newScreen && (!net().isOnline || api.networkUnavailable())) return;
      const picked = pickReadyRetest(retests, Date.now(), lastCheckAt);
      retests = picked.queue;
      if (!picked.ready) return;
      const r = await timed(api.getWrapUpCards([], [picked.ready.lemmaId], ss.session_id, true));
      wait(r.ms);
      if (r.error || !r.value?.length) return; // stays queued; tried again at the next card
      lastCheckAt = Date.now();
      retests = retests.filter(e => e.lemmaId !== picked.ready.lemmaId);
      if (lost()) checksAfterLoss++;
      await answer(ss, -picked.ready.lemmaId, picked.ready.lemmaId, false);
    };

    const load = async () => {
      const r = await timed(api.getSentenceReviewSession("reading"));
      wait(r.ms);
      if (r.error) throw r.error;
      await os.activateCachedSession("reading", r.value);
      return r.value;
    };

    let ss = await load();
    // The phone was put away once before the ride: the app went to the
    // background, and the reserve is filled only then.
    await timed(api.topUpOfflineReserve("reading"));
    outer: while (Date.now() - start < ONLINE_MS + LOSS_MS) {
      for (let i = 0; i < ss.items.length; i++) {
        if (lost() && signal === "up") setSignal(kind);
        if (Date.now() - start >= ONLINE_MS + LOSS_MS) break outer;
        await maybeCheck(ss);
        const item = ss.items[i];
        const missed = rand() < MISS_RATE;
        if (missed) retests = [...retests.filter(e => e.lemmaId !== item.primary_lemma_id),
          { lemmaId: item.primary_lemma_id, failedAtMs: Date.now(), cardsSince: 0 }];
        await answer(ss, item.sentence_id, item.primary_lemma_id, missed);
        if (i === ss.items.length - 3) { api.warmSentences(); api.prefetchSessions("reading", true).catch(() => {}); }
      }
      await os.dropCachedSession("reading", ss.session_id);
      try { ss = await load(); } catch { ranOut = true; break; }
    }
    setSignal("up");
    // Reconnect: the app flushes on the online event and after each answer.
    for (let n = 0; n < 5 && (await sq.pendingCount()) > 0; n++) await timed(sq.flushQueue());
    result = { cardsAfterLoss, checksAfterLoss, blankSecondsAfterLoss: blank / 1000,
      longestBlankSeconds: longest / 1000, ranOut, practised };
  });
  return result;
}

beforeEach(() => jest.useFakeTimers({ now: new Date("2026-12-01T08:00:00Z") }));
afterEach(() => jest.useRealTimers());

const NEW_SCREEN = true;

it("train ride with mistakes", async () => {
  const lines: string[] = [];
  for (const kind of ["off", "dead"] as const) {
    const rs: RideResult[] = [];
    for (let seed = 1; seed <= 8; seed++) {
      for (const k of Object.keys(store)) delete store[k];
      received.clear();
      setSignal("up");
      const r = await ride(kind, NEW_SCREEN, seed);
      expect(received.size).toBe(r.practised); // every answer reached the server once
      rs.push(r);
    }
    expect(Math.min(...rs.map(r => r.cardsAfterLoss))).toBeGreaterThanOrEqual(30);
    // At most one wait when the dead link is first noticed, then none.
    expect(Math.max(...rs.map(r => r.blankSecondsAfterLoss))).toBeLessThanOrEqual(20);
    const avg = (f: (r: RideResult) => number) => (rs.reduce((a, r) => a + f(r), 0) / rs.length).toFixed(0);
    lines.push(`${kind === "off" ? "no signal (airplane)" : "connected but dead  "}  `
      + `cards ${avg(r => r.cardsAfterLoss)} (min ${Math.min(...rs.map(r => r.cardsAfterLoss))})  `
      + `quick checks ${avg(r => r.checksAfterLoss)}  blank screen ${avg(r => r.blankSecondsAfterLoss)} s  `
      + `longest blank ${Math.max(...rs.map(r => r.longestBlankSeconds))} s  ran out ${rs.filter(r => r.ranOut).length}/8`);
  }
  console.log(`\n[${NEW_SCREEN ? "AFTER" : "BEFORE"}] 30 minutes without signal, 30% of cards with a missed word (8 rides each):\n` + lines.join("\n"));
}, 300_000);
