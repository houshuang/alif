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
};

export type LadderNext = {
  theta: number;
  target_difficulty: number;
  supply_near_level: number;
  cards: LadderCard[];
};

export type LadderOutcome = "ear" | "ear_checked" | "partial" | "text" | "none";

export type LadderReview = {
  item_id: number;
  outcome: LadderOutcome;
  rate: number;
  replays: number;
  missed_lemma_ids: number[];
  response_ms: number | null;
  client_review_id: string;
};

/** What the learner has seen of the current card. */
export type LadderStage = "listen" | "arabic" | "check" | "check_after_text";

/** Reveal steps: translation straight from audio keeps "I had it" as a by-ear answer;
 * once the Arabic has been read, understanding no longer counts as by ear. */
export function stageAfterTranslation(stage: LadderStage): LadderStage {
  return stage === "arabic" ? "check_after_text" : "check";
}

export function answersFor(stage: LadderStage): { label: string; outcome: LadderOutcome }[] {
  switch (stage) {
    case "listen":
      return [{ label: "Understood", outcome: "ear" }];
    case "arabic":
      return [{ label: "Got it from the text", outcome: "text" }];
    case "check":
      return [
        { label: "I had it", outcome: "ear_checked" },
        { label: "Partly", outcome: "partial" },
        { label: "Missed it", outcome: "none" },
      ];
    case "check_after_text":
      return [
        { label: "Got it from the text", outcome: "text" },
        { label: "Not understood", outcome: "none" },
      ];
  }
}

/** Append fresh cards, skipping any already queued. */
export function mergeQueue(queue: LadderCard[], incoming: LadderCard[]): LadderCard[] {
  const seen = new Set(queue.map(c => c.item_id));
  return [...queue, ...incoming.filter(c => !seen.has(c.item_id))];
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
