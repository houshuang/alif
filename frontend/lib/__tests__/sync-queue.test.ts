import AsyncStorage from "@react-native-async-storage/async-storage";
import { syncEvents } from "../sync-events";
import { invalidateDataCaches } from "../offline-store";
import { enqueueReview, flushQueue, removeFromQueue, pendingCount } from "../sync-queue";

// Mock modules that sync-queue imports
jest.mock("../sync-events", () => ({
  syncEvents: { emit: jest.fn(), on: jest.fn(), off: jest.fn() },
}));
jest.mock("../offline-store", () => ({
  invalidateSessions: jest.fn(),
  invalidateDataCaches: jest.fn().mockResolvedValue(undefined),
  updateCachedStoryStatus: jest.fn(),
}));

const QUEUE_KEY = "@alif/sync-queue";
const mockFetch = jest.fn();
(global as any).fetch = mockFetch;

beforeEach(async () => {
  (AsyncStorage as any)._store[QUEUE_KEY] = undefined;
  delete (AsyncStorage as any)._store[QUEUE_KEY];
  mockFetch.mockReset();
  jest.clearAllMocks();
});

describe("enqueueReview", () => {
  it("adds an entry to the queue", async () => {
    await enqueueReview("sentence", { sentence_id: 1 }, "review-1");

    const raw = (AsyncStorage as any)._store[QUEUE_KEY];
    const queue = JSON.parse(raw);
    expect(queue).toHaveLength(1);
    expect(queue[0].client_review_id).toBe("review-1");
    expect(queue[0].type).toBe("sentence");
    expect(queue[0].payload.sentence_id).toBe(1);
    expect(queue[0].attempts).toBe(0);
  });

  it("appends to existing queue", async () => {
    await enqueueReview("sentence", { sentence_id: 1 }, "review-1");
    await enqueueReview("sentence", { sentence_id: 2 }, "review-2");

    const count = await pendingCount();
    expect(count).toBe(2);
  });
});

describe("removeFromQueue", () => {
  it("removes matching entry and returns true", async () => {
    await enqueueReview("sentence", { sentence_id: 1 }, "review-1");
    await enqueueReview("sentence", { sentence_id: 2 }, "review-2");

    const found = await removeFromQueue("review-1");
    expect(found).toBe(true);

    const count = await pendingCount();
    expect(count).toBe(1);

    const raw = (AsyncStorage as any)._store[QUEUE_KEY];
    const queue = JSON.parse(raw);
    expect(queue[0].client_review_id).toBe("review-2");
  });

  it("returns false when entry not found", async () => {
    await enqueueReview("sentence", { sentence_id: 1 }, "review-1");

    const found = await removeFromQueue("nonexistent");
    expect(found).toBe(false);

    const count = await pendingCount();
    expect(count).toBe(1);
  });

  it("works on empty queue", async () => {
    const found = await removeFromQueue("anything");
    expect(found).toBe(false);
  });
});

describe("pendingCount", () => {
  it("returns 0 for empty queue", async () => {
    expect(await pendingCount()).toBe(0);
  });

  it("returns correct count", async () => {
    await enqueueReview("sentence", {}, "r-1");
    await enqueueReview("sentence", {}, "r-2");
    await enqueueReview("sentence", {}, "r-3");

    expect(await pendingCount()).toBe(3);
  });
});

describe("durable retries", () => {
  it("never drops a review after repeated server failures", async () => {
    await enqueueReview("sentence", {
      sentence_id: 1,
      primary_lemma_id: 42,
      comprehension_signal: "understood",
    }, "durable-review");
    mockFetch.mockResolvedValue({ ok: false, status: 500 });

    for (let i = 0; i < 10; i++) {
      await flushQueue();
    }

    expect(await pendingCount()).toBe(1);
    const queue = JSON.parse((AsyncStorage as any)._store[QUEUE_KEY]);
    expect(queue[0].client_review_id).toBe("durable-review");
    expect(queue[0].attempts).toBe(10);
  });
});

it("sends parallel evidence to the isolated journal endpoint and retains it on failure", async () => {
  const payload = { reader_id: "parallel-reading", client_event_id: "parallel:sync:1", kind: "complete" };
  await enqueueReview("parallel_reading_event", payload, "parallel:sync:1");
  mockFetch.mockResolvedValueOnce({ ok: false, status: 503 });
  expect((await flushQueue()).failed).toBe(1);
  expect(await pendingCount()).toBe(1);
  mockFetch.mockResolvedValueOnce({ ok: true, json: async () => ({ status: "recorded" }) });
  expect((await flushQueue()).synced).toBe(1);
  expect(await pendingCount()).toBe(0);
  expect(syncEvents.emit).not.toHaveBeenCalledWith("synced");
  expect(invalidateDataCaches).not.toHaveBeenCalled();
  expect(mockFetch).toHaveBeenLastCalledWith(expect.stringContaining("/api/books/parallel/events"), expect.objectContaining({ method: "POST", body: JSON.stringify(payload) }));
});

it("keeps a queued misread mark alongside the answer it marks", async () => {
  const answer = { client_attempt_id: "pair-answer-2", session_id: "reading-session", question_index: 1, chosen_lemma_id: 11, assisted: false };
  await enqueueReview("confusion_attempt", { ...answer, pair_id: 7 }, answer.client_attempt_id);
  await enqueueReview("confusion_attempt", { ...answer, misread: true, pair_id: 7 }, `${answer.client_attempt_id}-misread`);
  mockFetch.mockResolvedValue({ ok: true, json: async () => ({ correct: false }) });
  expect((await flushQueue()).synced).toBe(2);
  expect(mockFetch).toHaveBeenCalledWith(expect.stringContaining("/api/confusions/7/attempts"), expect.objectContaining({ body: JSON.stringify(answer) }));
  expect(mockFetch).toHaveBeenCalledWith(expect.stringContaining("/api/confusions/7/attempts"), expect.objectContaining({ body: JSON.stringify({ ...answer, misread: true }) }));
});

it("keeps pair practice durable and sends it separately from FSRS reviews", async () => {
  const answer = { client_attempt_id: "pair-answer-1", session_id: "reading-session", question_index: 2, chosen_lemma_id: 10, assisted: false };
  await enqueueReview("confusion_attempt", { ...answer, pair_id: 7 }, answer.client_attempt_id);
  mockFetch.mockResolvedValueOnce({ ok: false, status: 503 });
  expect((await flushQueue()).failed).toBe(1);
  expect(await pendingCount()).toBe(1);
  mockFetch.mockResolvedValueOnce({ ok: true, json: async () => ({ correct: true }) });
  expect((await flushQueue()).synced).toBe(1);
  expect(await pendingCount()).toBe(0);
  expect(mockFetch).toHaveBeenLastCalledWith(expect.stringContaining("/api/confusions/7/attempts"), expect.objectContaining({ body: JSON.stringify(answer) }));
  expect(syncEvents.emit).not.toHaveBeenCalledWith("synced");
  expect(invalidateDataCaches).not.toHaveBeenCalled();
});
