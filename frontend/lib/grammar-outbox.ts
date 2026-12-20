import { sendGrammarOp } from "./api";
import { flushGrammarOutbox, GrammarOp, loadGrammarOutbox, saveGrammarOutbox } from "./grammar-checks";

// One chain for the whole app: the screen and the cards between sentences share the stored
// outbox, and an undo must see whether its answer was already sent.
let chain: Promise<void> = Promise.resolve();

/** Change the stored outbox, then send what it holds, in order. Resolves when the attempt is over. */
export function queueGrammarOps(change: (ops: GrammarOp[]) => GrammarOp[] = ops => ops): Promise<void> {
  chain = chain
    .then(async () => saveGrammarOutbox(await flushGrammarOutbox(change(await loadGrammarOutbox()), sendGrammarOp)))
    .catch(() => {});
  return chain;
}
