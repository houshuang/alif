import AsyncStorage from "@react-native-async-storage/async-storage";
import type { WrapUpCard } from "../types";

const KEY = "@alif/phrase-followups-answered/v1";
const KEEP_MS = 30 * 24 * 60 * 60 * 1000;
let writes: Promise<void> = Promise.resolve();

/** Lemma id → when its phrase follow-up was last answered "Got it" on this device. */
export type AnsweredFollowups = Map<number, number>;

/** Queues are downloaded ahead of time, so a queue built before an answer still
 * carries that word's phrase card. The card is owed only when its miss is newer
 * than the last answered phrase for the word. */
export function followupStillOwed(card: WrapUpCard, answered: AnsweredFollowups): boolean {
  const answeredAtMs = answered.get(card.lemma_id);
  if (answeredAtMs === undefined) return true;
  const missedAtMs = Date.parse(card.fragment?.missed_at ?? "");
  return Number.isFinite(missedAtMs) && missedAtMs > answeredAtMs;
}

export async function loadAnsweredFollowups(nowMs = Date.now()): Promise<AnsweredFollowups> {
  try {
    const raw = JSON.parse((await AsyncStorage.getItem(KEY)) ?? "[]");
    const entries = Array.isArray(raw) ? raw.filter((e: unknown): e is [number, number] =>
      Array.isArray(e) && Number.isInteger(e[0]) && Number.isFinite(e[1]) && nowMs - e[1] < KEEP_MS
    ) : [];
    return new Map(entries);
  } catch {
    return new Map();
  }
}

export function saveAnsweredFollowups(answered: AnsweredFollowups): void {
  const snapshot = JSON.stringify([...answered.entries()]);
  writes = writes.catch(() => {}).then(() => AsyncStorage.setItem(KEY, snapshot));
  void writes.catch(() => {});
}
