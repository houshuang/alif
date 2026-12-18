import { followupStillOwed } from "../followup-store";
import type { WrapUpCard } from "../../types";

function card(lemmaId: number, missedAt?: string): WrapUpCard {
  return {
    lemma_id: lemmaId,
    fragment: { id: 1, arabic: "حادث سيارة", english: "a car accident", transliteration: null, target_surface: "حادث", missed_at: missedAt },
  } as WrapUpCard;
}

const answeredAt = Date.parse("2026-12-17T10:51:00Z");

describe("followupStillOwed", () => {
  it("shows a phrase for a word with no answered phrase", () => {
    expect(followupStillOwed(card(5018, "2026-12-16T10:37:55+00:00"), new Map())).toBe(true);
  });

  it("drops the card from a queue built before the answer", () => {
    const answered = new Map([[5018, answeredAt]]);
    expect(followupStillOwed(card(5018, "2026-12-16T10:37:55+00:00"), answered)).toBe(false);
    expect(followupStillOwed(card(5018), answered)).toBe(false);
  });

  it("shows a phrase again after a newer miss of the same word", () => {
    const answered = new Map([[5018, answeredAt]]);
    expect(followupStillOwed(card(5018, "2026-12-19T08:00:00+00:00"), answered)).toBe(true);
    expect(followupStillOwed(card(77, "2026-12-01T08:00:00+00:00"), answered)).toBe(true);
  });
});
