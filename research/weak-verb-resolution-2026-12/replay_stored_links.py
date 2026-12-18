"""Read-only: where the missing short verb forms occur in verified sentence words."""
import sys; sys.path.insert(0, '/opt/alif/backend')
from collections import Counter, defaultdict
from app.database import SessionLocal
from app.models import Lemma, Sentence, SentenceWord
from app.services import sentence_validator as sv
from app.services.sentence_validator import (normalize_arabic, normalize_alef, strip_diacritics,
    build_comprehensive_lemma_lookup, _final_weak_verb_forms)
db = SessionLocal()
L = {l.lemma_id: l for l in db.query(Lemma).all()}
lk = build_comprehensive_lemma_lookup(db)
def nb(v): return normalize_alef(sv.strip_punctuation(sv.strip_tatweel(strip_diacritics(v.strip()))))
def canon(i):
    seen=set()
    while i in L and L[i].canonical_lemma_id and i not in seen: seen.add(i); i=L[i].canonical_lemma_id
    return i
cand = defaultdict(set); marked = 0; nverb = 0
for l in L.values():
    if l.pos != 'verb' or l.canonical_lemma_id or not isinstance(l.forms_json, dict): continue
    pres = l.forms_json.get('present')
    if not isinstance(pres, str) or not pres.strip(): continue
    nverb += 1
    if sum(1 for ch in pres if '\u064b' <= ch <= '\u0652') >= 2: marked += 1
    pb = nb(pres); past = normalize_arabic(l.lemma_ar_bare)
    stored = {k: nb(v) for k, v in l.forms_json.items() if isinstance(v, str) and v.strip() and k.startswith(('present','past','imperative'))}
    for f in _final_weak_verb_forms(past, stored):
        if f in {p + pb[1:-1] for p in 'ياتن'}: cand[f].add(l.lemma_id)
    if len(pb) >= 4 and pb[-2] in 'اوي' and len(past) >= 3 and past[-2] == 'ا':
        for p in 'ياتن': cand[p + pb[1:-2] + pb[-1]].add(l.lemma_id)
        cand[pb[1:-2] + pb[-1]].add(l.lemma_id)
print('verbs with present', nverb, 'vocalized present', marked, 'candidate keys', len(cand))
NEG = {'لم','ولم','فلم','لا','ولا','فلا','لما'}
rows = (db.query(SentenceWord.sentence_id, SentenceWord.position, SentenceWord.surface_form, SentenceWord.lemma_id)
        .join(Sentence, Sentence.id == SentenceWord.sentence_id)
        .filter(Sentence.mappings_verified_at.isnot(None)).order_by(SentenceWord.sentence_id, SentenceWord.position).all())
print('verified tokens', len(rows))
st = Counter(); ex = defaultdict(Counter); prev = None
for sid, pos, surf, lid in rows:
    p = prev if prev and prev[0] == sid else None; prev = (sid, surf)
    n = nb(surf or '')
    keys = [(n, '')]
    if len(n) > 3 and n[0] in 'وف': keys.append((n[1:], n[0]))
    for k, pre in keys:
        if k not in cand: continue
        owner = lk.get(k)
        status = 'free' if owner is None else ('own' if owner in cand[k] else 'other')
        if pre and n in lk: continue   # whole word is a key of its own
        neg = bool(p and nb(p[1]) in NEG)
        agree = canon(lid) in cand[k] if lid else None
        tag = (status, 'len2' if len(k) == 2 else 'len3+', 'after-neg' if neg else 'elsewhere', 'verb' if agree else ('unmapped' if agree is None else 'other-word'))
        st[tag] += 1
        if len(ex[tag]) < 400: ex[tag][(surf, L[lid].lemma_ar if lid in L else '-', '/'.join(L[i].lemma_ar for i in cand[k]))] += 1
        break
for k in sorted(st): print(k, st[k])
for tag in sorted(ex):
    if tag[3] == 'other-word' or tag[0] != 'own':
        print(tag); [print('    ', v, *x) for x, v in ex[tag].most_common(14)]
db.rollback()
