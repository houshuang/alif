import { answersFor, flushOutbox, mergeQueue, stageAfterTranslation, LadderCard, LadderReview } from "../listening-ladder";

const card = (id: number) => ({ item_id: id } as LadderCard);
const review = (id: number) => ({ item_id: id, client_review_id: `r${id}` } as LadderReview);

test("translation from audio keeps a by-ear answer; after reading it does not", () => {
  expect(stageAfterTranslation("listen")).toBe("check");
  expect(answersFor("check").map(a => a.outcome)).toContain("ear_checked");
  expect(stageAfterTranslation("arabic")).toBe("check_after_text");
  expect(answersFor("check_after_text").map(a => a.outcome)).not.toContain("ear_checked");
  expect(answersFor("check_after_text").map(a => a.outcome)).not.toContain("ear");
});

test("queue merge skips cards already queued", () => {
  expect(mergeQueue([card(1), card(2)], [card(2), card(3)]).map(c => c.item_id)).toEqual([1, 2, 3]);
});

test("outbox keeps order on a network failure and drops rejected reviews", async () => {
  const sent: number[] = [];
  const left = await flushOutbox([review(1), review(2), review(3), review(4)], async r => {
    if (r.item_id === 2) throw new Error("API error 404: gone");
    if (r.item_id === 3) throw new Error("Network request failed");
    sent.push(r.item_id);
  });
  expect(sent).toEqual([1]);
  expect(left.map(r => r.item_id)).toEqual([3, 4]);
});
