// Responsiveness timings attached to the next card_shown event:
// transition_ms = answer tap → next card committed; lookup_ms = word tap →
// word panel filled, for each tap on the previous card.

let answeredAt: number | null = null;
let lookupMs: number[] = [];
const MAX_LOOKUPS_PER_CARD = 20;

export function markAnswered(now: number = Date.now()): void {
  answeredAt = now;
}

export function recordLookupMs(ms: number): void {
  if (lookupMs.length < MAX_LOOKUPS_PER_CARD) lookupMs.push(Math.round(ms));
}

/** The timings collected since the last card was shown; clears them. */
export function takePerfDetail(now: number = Date.now()): { transition_ms?: number; lookup_ms?: number[] } | null {
  const detail: { transition_ms?: number; lookup_ms?: number[] } = {};
  if (answeredAt != null) detail.transition_ms = now - answeredAt;
  if (lookupMs.length > 0) detail.lookup_ms = lookupMs;
  answeredAt = null;
  lookupMs = [];
  return Object.keys(detail).length > 0 ? detail : null;
}
