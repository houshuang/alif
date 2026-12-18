"""Replay the resolver over a snapshot with one environment switch off and on.

Usage (from backend/, read-only):
    PYTHONPATH=. python ../research/resolver-patterns-2026-12/replay_switch.py SNAPSHOT.db ALIF_ACCUSATIVE_ALIF_FIRST [--strict]

Every word of every verified sentence and every story word is resolved twice,
with its preceding token. Words whose answer, tie or guess state changes are
grouped by transition against the stored link ("right" = the stored link).
Other switches keep the value they have in the environment.
"""
import json, os, sqlite3, sys
from collections import Counter, defaultdict
from types import SimpleNamespace

from app.services import sentence_validator as sv

snapshot = sys.argv[1]
SWITCH = sys.argv[2]
strict = "--strict" in sys.argv
db = sqlite3.connect(f"file:{snapshot}?mode=ro", uri=True)
lemmas = []
for lid, ar, bare, pos, forms, canon, gates, cat, gloss in db.execute(
    "select lemma_id, lemma_ar, lemma_ar_bare, pos, forms_json, canonical_lemma_id, gates_completed_at, word_category, gloss_en from lemmas"
):
    lemmas.append(SimpleNamespace(lemma_id=lid, lemma_ar=ar, lemma_ar_bare=bare, pos=pos,
        forms_json=json.loads(forms) if forms else None, canonical_lemma_id=canon,
        gates_completed_at=gates, word_category=cat, gloss_en=gloss, function_word_override=None))
L = {l.lemma_id: l for l in lemmas}
lookup = sv.build_lemma_lookup([l for l in lemmas if l.canonical_lemma_id is None])
print("lemmas", len(L), "short spellings", len(lookup.short_verb_analyses))


def canon(i):
    seen = set()
    while i in L and L[i].canonical_lemma_id and i not in seen:
        seen.add(i); i = L[i].canonical_lemma_id
    return i


def name(i):
    return f"{L[i].lemma_ar}" if i in L else "-"


def resolve(surface, preceding, enabled):
    os.environ[SWITCH] = "1" if enabled else "0"
    p = sv.LemmaMatchProvenance()
    i = sv.lookup_lemma_id(surface, lookup, p, strict_fallback=strict, preceding=preceding)
    return i, p.is_guess, p.homograph_tie, tuple(p.tied_lemma_ids), p.layer


cache = {}
def both(surface, preceding):
    ctx = sv._jussive_context(preceding)
    key = (surface, preceding if ctx else None)
    if key not in cache:
        cache[key] = (resolve(surface, preceding if ctx else None, False), resolve(surface, preceding if ctx else None, True))
    return cache[key]


def run(label, rows):
    stats = Counter(); examples = defaultdict(Counter); total = 0
    prev = None
    for owner, surface, stored in rows:
        preceding = prev[1] if prev and prev[0] == owner else None
        prev = (owner, surface)
        if not surface:
            continue
        total += 1
        (b, b_guess, b_tie, b_tied, b_layer), (n, n_guess, n_tie, n_tied, n_layer) = both(surface, preceding)
        if (b, b_tie, b_tied) == (n, n_tie, n_tied):
            continue
        st = canon(stored) if stored else None
        def judge(i, guess):
            if i is None: return "unresolved"
            return ("right" if canon(i) == st else "other") + ("(guess)" if guess else "")
        if b != n:
            kind = f"{judge(b, b_guess)} → {judge(n, n_guess)}" + (" +tie" if n_tie else "")
        else:
            offered_stored = st in {canon(x) for x in n_tied}
            kind = f"{judge(b, b_guess)} stays, tie added" + (" holding the stored word" if offered_stored and canon(b) != st else "")
        stats[kind] += 1
        examples[kind][(preceding or "", surface, name(b), name(n), "/".join(name(x) for x in n_tied), name(st))] += 1
    print(f"\n== {label}: {total} words, mode {'strict' if strict else 'default'}")
    for kind, count in stats.most_common():
        print(f"  {count:5d}  {kind}")
    for kind, count in stats.most_common():
        print(f"\n  -- {kind} ({count}) : preceding | surface | before | after | offered | stored")
        for ex, c in examples[kind].most_common(40):
            print("    ", c, " | ".join(ex))


run("verified sentence words", db.execute(
    "select sw.sentence_id, sw.surface_form, sw.lemma_id from sentence_words sw join sentences s on s.id = sw.sentence_id "
    "where s.mappings_verified_at is not null order by sw.sentence_id, sw.position"))
run("story words", db.execute(
    "select story_id, surface_form, lemma_id from story_words order by story_id, position"))
