import { useEffect, useRef, useState } from "react";
import { getGrammarNext, logCardShown } from "../api";
import { GrammarItem } from "../grammar-checks";

/** One grammar check after this many submitted sentence cards; 0 switches the cards off. */
export const GRAMMAR_EVERY = 5;
const FETCH = 6;

/** Whether this submission boundary gets a grammar check. Another exercise at the same
 *  boundary (mix-up pair practice) goes first; the check then waits for the next one. */
export function interludeDue(sinceLast: number, boundaryTaken: boolean, every: number = GRAMMAR_EVERY): boolean {
  return every > 0 && sinceLast >= every && !boundaryTaken;
}

/** Grammar checks between sentence cards (`grammar_interlude_v1`). Items are fetched when a
 *  session starts and when the stock runs out; without the network there are none. Nothing
 *  here touches the session queue or its cards. */
export function useGrammarInterlude(sessionId: string | null, enabled: boolean) {
  const [active, setActive] = useState<GrammarItem | null>(null);
  const stock = useRef<GrammarItem[]>([]);
  const shown = useRef(new Set<number>());
  const since = useRef(0);
  const fetching = useRef(false);

  function refill() {
    if (fetching.current || GRAMMAR_EVERY <= 0) return;
    fetching.current = true;
    getGrammarNext(null, [...shown.current], FETCH, { due: true, grouped: false })
      .then(out => { stock.current = out.items.filter(i => !shown.current.has(i.item_id)); })
      .catch(() => {})
      .finally(() => { fetching.current = false; });
  }

  useEffect(() => {
    if (sessionId && enabled && stock.current.length < 2) refill();
  }, [sessionId, enabled]);

  function submitted(boundaryTaken: boolean) {
    if (!enabled || !sessionId || active) return;
    since.current++;
    if (!interludeDue(since.current, boundaryTaken)) return;
    const item = stock.current.shift();
    if (stock.current.length < 2) refill();
    if (!item) return;
    shown.current.add(item.item_id);
    since.current = 0;
    logCardShown({ card_type: "grammar_check", session_id: sessionId, detail: { item_id: item.item_id, category: item.category } });
    setActive(item);
  }

  return { active, submitted, close: () => setActive(null) };
}
