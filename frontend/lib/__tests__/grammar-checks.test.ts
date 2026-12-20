import { flushGrammarOutbox, GrammarOp, GrammarSummary, mixedRuns, openCount, shownText, withUndo } from "../grammar-checks";

const answer = (id: string): GrammarOp => ({
  kind: "answer",
  answer: { item_id: 1, chosen_index: 0, response_ms: 1, tashkeel_shown: false, client_answer_id: id },
});

test("shown text drops the marks unless a display form or tashkeel is set", () => {
  expect(shownText({ arabic: "كَتَبْنَا", display: null }, false)).toBe("كتبنا");
  expect(shownText({ arabic: "كُتِبَ", display: "كُتب" }, false)).toBe("كُتب");
  expect(shownText({ arabic: "كُتِبَ", display: "كُتب" }, true)).toBe("كُتِبَ");
});

test("open items are the unanswered plus those last answered wrong", () => {
  const row = (items: number, answered: number, wrong_now: number) => ({ items, answered, first_correct: 0, wrong_now });
  const summary = {
    categories: { number: row(10, 4, 1), comparative: row(2, 2, 0), person: row(0, 0, 0), role: row(5, 0, 0), tense: row(3, 3, 3) },
  } as GrammarSummary;
  expect(openCount(summary, "number")).toBe(7);
  expect(openCount(summary, null)).toBe(7 + 0 + 0 + 5 + 3);
});

test("a line of English with Arabic words is cut into runs in order", () => {
  expect(mixedRuns("زارنا = زار (he visited) + ـنا (us).")).toEqual([
    { text: "زارنا", arabic: true },
    { text: " = ", arabic: false },
    { text: "زار", arabic: true },
    { text: " (he visited) + ", arabic: false },
    { text: "ـنا", arabic: true },
    { text: " (us).", arabic: false },
  ]);
});

test("undoing an unsent answer removes it; undoing a sent one queues the withdrawal", () => {
  expect(withUndo([answer("a"), answer("b")], "b")).toEqual([answer("a")]);
  expect(withUndo([answer("a")], "sent")).toEqual([answer("a"), { kind: "undo", client_answer_id: "sent" }]);
});

test("flush keeps everything from the first network failure and drops a rejected entry", async () => {
  const sent: string[] = [];
  const send = async (op: GrammarOp) => {
    const id = op.kind === "answer" ? op.answer.client_answer_id : op.client_answer_id;
    if (id === "bad") throw new Error("API error 404");
    if (id === "down") throw new Error("Network request failed");
    sent.push(id);
  };
  const left = await flushGrammarOutbox([answer("a"), answer("bad"), answer("down"), answer("c")], send);
  expect(sent).toEqual(["a"]);
  expect(left).toEqual([answer("down"), answer("c")]);
});

test("a grammar check comes after every fifth sentence card unless another exercise takes the boundary", () => {
  const { interludeDue } = require("../review/use-grammar-interlude");
  expect(interludeDue(4, false, 5)).toBe(false);
  expect(interludeDue(5, false, 5)).toBe(true);
  expect(interludeDue(5, true, 5)).toBe(false);   // pair practice first; the check waits
  expect(interludeDue(6, false, 5)).toBe(true);
  expect(interludeDue(50, false, 0)).toBe(false);  // switched off
});
