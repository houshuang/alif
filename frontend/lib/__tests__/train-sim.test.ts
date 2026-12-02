/**
 * Train-ride simulation: drives the real session cache, prefetch and sync
 * queue the way app/index.tsx does, against a fake server, and measures how
 * many cards can be practised after the signal is lost.
 */
import AsyncStorage from "@react-native-async-storage/async-storage";

jest.mock("../sync-events", () => ({
  syncEvents: { emit: jest.fn(), on: jest.fn(), off: jest.fn() },
}));
// One shared object, so every isolated module copy sees the same network state.
jest.mock("../net-status", () => {
  const g = global as any;
  g.__simNet ??= { isOnline: true, start: () => {}, subscribe: () => () => {} };
  return { netStatus: g.__simNet };
});

const store = (AsyncStorage as any)._store;
(global as any).__simNet ??= { isOnline: true, start: () => {}, subscribe: () => () => {} };
const net = () => (global as any).__simNet;

// --- fake server -----------------------------------------------------------
let signal: "up" | "off" | "dead" = "up";
let nextSentence = 1;
let nextSession = 1;
const received = new Map<string, number>(); // client_review_id -> sentence
let duplicates = 0;
let sessionDownloads = 0;

function ok(data: unknown) {
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(data), text: () => Promise.resolve("") });
}
(global as any).fetch = jest.fn((url: string, init?: any) => {
  if (signal !== "up") return Promise.reject(new Error("Network request failed"));
  if (url.includes("/api/review/next-sentences")) {
    sessionDownloads++;
    const items = Array.from({ length: 10 }, () => {
      const id = nextSentence++;
      return { sentence_id: id, primary_lemma_id: id, words: [] };
    });
    return ok({ session_id: `s${nextSession++}`, items, total_due_words: 10, covered_due_words: 10, intro_candidates: [] });
  }
  if (url.includes("/api/review/sync")) {
    const body = JSON.parse(init.body);
    const results = body.reviews.map((r: any) => {
      const dup = received.has(r.client_review_id);
      if (dup) duplicates++;
      received.set(r.client_review_id, r.payload.sentence_id);
      return { client_review_id: r.client_review_id, status: dup ? "duplicate" : "ok" };
    });
    return ok({ results });
  }
  return ok({}); // word lookups, warm-sentences
});

function setSignal(s: typeof signal) {
  signal = s;
  net().isOnline = s !== "off"; // "dead": the phone says connected, nothing gets through
}

/**
 * Fresh install, practise as the review screen does, lose the signal after
 * `lossAt` cards, continue until no card can load, then regain the signal.
 */
async function ride(lossAt: number, kind: "off" | "dead") {
  let result!: { practised: number; afterLoss: number };
  await jest.isolateModulesAsync(async () => {
    const api = require("../api");
    const os = require("../offline-store");
    const sq = require("../sync-queue");
    const load = async () => {
      const ss = await api.getSentenceReviewSession("reading");
      await os.activateCachedSession("reading", ss);
      await api.prefetchSessions("reading"); // startup preload (throttled, single-flight)
      return ss;
    };
    let practised = 0, afterLoss = 0;
    let ss = await load();
    // The phone was put away once before the ride: the app went to the
    // background, and the reserve is filled only then.
    await api.topUpOfflineReserve("reading");
    while (practised < 200) {
      for (let i = 0; i < ss.items.length; i++) {
        if (practised === lossAt) setSignal(kind);
        const item = ss.items[i];
        await api.submitSentenceReview({
          sentence_id: item.sentence_id, primary_lemma_id: item.primary_lemma_id,
          comprehension_signal: "understood", session_id: ss.session_id, review_mode: "reading",
        });
        practised++;
        if (signal !== "up") afterLoss++;
        // Near-end preload: index.tsx fires it when cardIndex >= totalCards - 3.
        if (i === ss.items.length - 3) {
          const before = sessionDownloads;
          await api.prefetchSessions("reading", true).catch(() => {});
          // During practice: at most the one queue ahead, never a burst.
          expect(sessionDownloads - before).toBeLessThanOrEqual(1);
        }
      }
      await os.dropCachedSession("reading", ss.session_id); // batch end
      try { ss = await load(); } catch { break; }           // "No sessions available offline"
    }
    setSignal("up");
    await sq.flushQueue();
    result = { practised, afterLoss };
  });
  return result;
}

it("train ride: cards practised after the signal drops", async () => {
  const rows: string[] = [];
  for (const kind of ["off", "dead"] as const) {
    const after: number[] = [];
    for (let lossAt = 12; lossAt < 32; lossAt++) {
      for (const k of Object.keys(store)) delete store[k];
      received.clear();
      duplicates = 0;
      setSignal("up");
      const r = await ride(lossAt, kind);
      after.push(r.afterLoss);
      // Back online: every answer, including those given offline, reached the server once.
      expect(received.size).toBe(r.practised);
      expect(duplicates).toBe(0);
    }
    const min = Math.min(...after), max = Math.max(...after);
    const avg = after.reduce((a, b) => a + b, 0) / after.length;
    // The offline reserve (30 cards) plus the rest of the current batch.
    expect(min).toBeGreaterThanOrEqual(30);
    rows.push(`${kind === "off" ? "no signal (airplane)  " : "connected but dead    "}min ${min}  avg ${avg.toFixed(1)}  max ${max}   [${after.join(" ")}]`);
  }
  console.log("\nCards practised after the signal drops (drop at card 12..31 of the ride):\n" + rows.join("\n"));
}, 120_000);
