"""Resolve every verified sentence word and story word against two snapshots'
vocabularies (before and after a dictionary repair) and list what changes.

Usage (from backend/, read-only):
    PYTHONPATH=. python ../research/resolver-patterns-2026-12/compare_snapshots.py BEFORE.db AFTER.db

The words and their stored links are read from BEFORE.db; "right" means the
resolver's answer is the stored link.
"""
import json, sqlite3, sys
from collections import Counter
from types import SimpleNamespace

from app.services import sentence_validator as sv


def load(path):
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    lemmas = [SimpleNamespace(lemma_id=a, lemma_ar=b, lemma_ar_bare=c, pos=d,
                              forms_json=json.loads(e) if e else None, canonical_lemma_id=f)
              for a, b, c, d, e, f in db.execute(
                  "select lemma_id, lemma_ar, lemma_ar_bare, pos, forms_json, canonical_lemma_id from lemmas")]
    by_id = {l.lemma_id: l for l in lemmas}
    return db, by_id, sv.build_lemma_lookup([l for l in lemmas if l.canonical_lemma_id is None])


def canon(by_id, i):
    seen = set()
    while i in by_id and by_id[i].canonical_lemma_id and i not in seen:
        seen.add(i); i = by_id[i].canonical_lemma_id
    return i


db, before_ids, before = load(sys.argv[1])
_, after_ids, after = load(sys.argv[2])
cache = {}
stats, rows = Counter(), Counter()
previous = None
WORDS = (
    "select 's', sw.sentence_id, sw.surface_form, sw.lemma_id, sw.position from sentence_words sw "
    "join sentences s on s.id = sw.sentence_id where s.mappings_verified_at is not null "
    "union all select 't', story_id, surface_form, lemma_id, position from story_words order by 1, 2, 5"
)
for table, owner, surface, stored, _position in db.execute(WORDS):
    preceding = previous[2] if previous and previous[:2] == (table, owner) else None
    previous = (table, owner, surface)
    if not surface:
        continue
    particle = sv.preceding_if_evidence(preceding)
    key = (surface, particle)
    if key not in cache:
        a = sv.lookup_lemma_id(surface, before, sv.LemmaMatchProvenance(), preceding=particle)
        b = sv.lookup_lemma_id(surface, after, sv.LemmaMatchProvenance(), preceding=particle)
        cache[key] = (canon(before_ids, a) if a else None, canon(after_ids, b) if b else None)
    a, b = cache[key]
    if a == b:
        continue
    st = canon(before_ids, stored) if stored else None
    kind = ("onto the stored link" if b == st else "away from the stored link" if a == st else "neither")
    stats[kind] += 1
    name = lambda i: after_ids[i].lemma_ar if i in after_ids else "-"
    rows[(kind, surface, name(a), name(b), name(st))] += 1
for kind, count in stats.most_common():
    print(count, kind)
for (kind, surface, a, b, st), count in sorted(rows.items(), key=lambda item: (item[0][0], -item[1])):
    print(f"  {count:4} {kind[:6]} | {surface} | {a} → {b} | stored {st}")
