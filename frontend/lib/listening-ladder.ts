import AsyncStorage from "@react-native-async-storage/async-storage";

/** Listening Ladder: pure listening on sentences of well-known words, kept near 80%
 * understood by ear. Scheduling-inert; the server chooses cards by difficulty. */

export type LadderCard = {
  item_id: number;
  arabic_text: string;
  english_text: string;
  words: { surface: string; lemma_id: number | null }[];
  rate: number;
  difficulty: number;
  predicted_p: number;
  audio_url: string;
  /** "spoken" = played without case endings on content words. */
  style?: "full" | "spoken";
};

export type LadderNext = {
  theta: number;
  target_difficulty: number;
  supply_near_level: number;
  cards: LadderCard[];
};

export type LadderOutcome = "ear" | "ear_checked" | "partial" | "text" | "none" | "too_hard";

export type LadderReview = {
  item_id: number;
  outcome: LadderOutcome;
  rate: number;
  replays: number;
  missed_lemma_ids: number[];
  response_ms: number | null;
  client_review_id: string;
  style: "full" | "spoken";
  odd_sound?: boolean;
};

/** "Had it" after checking the Arabic or the translation still counts as understood
 * by ear: the learner decides whether the check confirmed what they heard. */
export type LadderChoice = "had" | "partly" | "missed" | "too_hard";

/** "Too hard" = not understood even when reading: the server retires the sentence and
 * leaves the listening level alone. */
export function outcomeFor(choice: LadderChoice, revealed: boolean): LadderOutcome {
  if (choice === "too_hard") return "too_hard";
  if (choice === "had") return revealed ? "ear_checked" : "ear";
  return choice === "partly" ? "partial" : "none";
}

/** Append fresh cards, skipping any already queued or answered in this session (the server
 * may not have stored a just-given answer when the next fetch arrives). */
export function mergeQueue(queue: LadderCard[], incoming: LadderCard[], answered: Set<number> = new Set()): LadderCard[] {
  const seen = new Set(queue.map(c => c.item_id));
  return [...queue, ...incoming.filter(c => !seen.has(c.item_id) && !answered.has(c.item_id))];
}

export function newReviewId(now: number = Date.now(), rand: () => number = Math.random): string {
  return `ll-${now.toString(36)}-${Math.floor(rand() * 1e9).toString(36)}`;
}

const OUTBOX_KEY = "alif.listeningLadder.outbox.v1";

export async function loadOutbox(): Promise<LadderReview[]> {
  try {
    const raw = await AsyncStorage.getItem(OUTBOX_KEY);
    return raw ? (JSON.parse(raw) as LadderReview[]) : [];
  } catch {
    return [];
  }
}

export async function saveOutbox(items: LadderReview[]): Promise<void> {
  await AsyncStorage.setItem(OUTBOX_KEY, JSON.stringify(items.slice(-200))).catch(() => {});
}

/** Send queued reviews in order; stop at the first network failure so order is kept.
 * The server ignores a repeated client_review_id, so a resend after a lost reply is safe. */
export async function flushOutbox(
  items: LadderReview[],
  send: (r: LadderReview) => Promise<unknown>,
): Promise<LadderReview[]> {
  let i = 0;
  for (; i < items.length; i++) {
    try {
      await send(items[i]);
    } catch (e: unknown) {
      const status = Number(/API error (\d{3})/.exec(String((e as Error)?.message ?? ""))?.[1]);
      if (status >= 400 && status < 500) continue; // rejected for good: drop it
      break;
    }
  }
  return items.slice(i);
}
