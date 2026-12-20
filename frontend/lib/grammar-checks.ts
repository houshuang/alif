import AsyncStorage from "@react-native-async-storage/async-storage";

export type GrammarCategory = "number" | "comparative" | "person" | "role" | "tense";

export interface GrammarItem {
  item_id: number;
  category: GrammarCategory;
  kind: "word" | "sentence";
  arabic: string;
  display: string | null;
  options: string[];
  answer_index: number;
  note: string | null;
  contrasts: (string | null)[] | null;
}

export interface GrammarSummary {
  categories: Record<GrammarCategory, { items: number; answered: number; first_correct: number; wrong_now: number }>;
  answers: number;
  guides: Partial<Record<GrammarCategory, string[]>>;
}

export interface GrammarAnswer {
  item_id: number;
  chosen_index: number;
  response_ms: number;
  tashkeel_shown: boolean;
  client_answer_id: string;
}

/** An answer to send, or the withdrawal of one already sent. */
export type GrammarOp = { kind: "answer"; answer: GrammarAnswer } | { kind: "undo"; client_answer_id: string };

export const GRAMMAR_CATEGORIES: GrammarCategory[] = ["number", "comparative", "person", "role", "tense"];

export const GRAMMAR_LABELS: Record<GrammarCategory, string> = {
  number: "Singular / plural",
  comparative: "Comparative",
  person: "Person",
  role: "Subject / object",
  tense: "Tense",
};

const MARKS = /[\u064B-\u0652\u0670\u0640]/g;

/** What the learner reads: the vowelled text, the authored display form, or the text without marks. */
export function shownText(item: Pick<GrammarItem, "arabic" | "display">, tashkeel: boolean): string {
  return tashkeel ? item.arabic : item.display ?? item.arabic.replace(MARKS, "");
}

/** Open items in a category: never answered, or last answered wrong. */
export function openCount(summary: GrammarSummary, category: GrammarCategory | null): number {
  const one = (c: GrammarCategory) => {
    const s = summary.categories[c];
    return s ? s.items - s.answered + s.wrong_now : 0;
  };
  return category ? one(category) : GRAMMAR_CATEGORIES.reduce((n, c) => n + one(c), 0);
}

/** Split an English line into plain and Arabic runs, so each Arabic run can take the Arabic font. */
export function mixedRuns(text: string): { text: string; arabic: boolean }[] {
  return text
    .split(/([\u0600-\u06FF…]+(?: [\u0600-\u06FF]+)*)/)
    .map((part, i) => ({ text: part, arabic: i % 2 === 1 }))
    .filter(run => run.text.length > 0);
}

export function newAnswerId(now: number = Date.now(), rand: () => number = Math.random): string {
  return `gc-${now.toString(36)}-${Math.floor(rand() * 1e9).toString(36)}`;
}

/** Add an undo. An answer still waiting to be sent is simply dropped; nothing reaches the server. */
export function withUndo(ops: GrammarOp[], clientAnswerId: string): GrammarOp[] {
  const waiting = ops.some(op => op.kind === "answer" && op.answer.client_answer_id === clientAnswerId);
  if (waiting) return ops.filter(op => !(op.kind === "answer" && op.answer.client_answer_id === clientAnswerId));
  return [...ops, { kind: "undo", client_answer_id: clientAnswerId }];
}

const OUTBOX_KEY = "alif.grammarChecks.outbox.v1";

export async function loadGrammarOutbox(): Promise<GrammarOp[]> {
  try {
    const raw = await AsyncStorage.getItem(OUTBOX_KEY);
    return raw ? (JSON.parse(raw) as GrammarOp[]) : [];
  } catch {
    return [];
  }
}

export async function saveGrammarOutbox(ops: GrammarOp[]): Promise<void> {
  await AsyncStorage.setItem(OUTBOX_KEY, JSON.stringify(ops.slice(-300))).catch(() => {});
}

/** Send in order and stop at the first network failure. The server ignores a repeated
 * client_answer_id, so a resend after a lost reply is safe; a 4xx is dropped for good. */
export async function flushGrammarOutbox(ops: GrammarOp[], send: (op: GrammarOp) => Promise<unknown>): Promise<GrammarOp[]> {
  let i = 0;
  for (; i < ops.length; i++) {
    try {
      await send(ops[i]);
    } catch (e: unknown) {
      const status = Number(/API error (\d{3})/.exec(String((e as Error)?.message ?? ""))?.[1]);
      if (status >= 400 && status < 500) continue;
      break;
    }
  }
  return ops.slice(i);
}
