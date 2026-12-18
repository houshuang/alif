"""Read-only: how the resolver treats shortened weak verbs and their look-alikes."""
import sys, json; sys.path.insert(0, '/opt/alif/backend')
from collections import Counter, defaultdict
from app.database import SessionLocal
from app.models import Lemma
from app.services import sentence_validator as sv
from app.services.sentence_validator import (normalize_arabic, normalize_alef, strip_diacritics,
    build_comprehensive_lemma_lookup, lookup_lemma_id, LemmaMatchProvenance, _final_weak_verb_forms)
db = SessionLocal()
L = {l.lemma_id: l for l in db.query(Lemma).all()}
lk = build_comprehensive_lemma_lookup(db)
def g(i):
    if i is None: return 'NONE'
    l = L.get(i); return f"#{i} {l.lemma_ar} [{l.pos}] {(l.gloss_en or '')[:20]}" if l else f"#{i}?"
CASES = [  # surface, expected headword bare (normalized), note
 ('تَنْسَ','نسي','la'),('أَرْضَ','رضي','lam'),('تَبْكِ','بكي','la'),('تَعْنِ','عني','lam'),('يَأْتِ','اتي','lam'),
 ('يَحُلْ','حل','?'),('يَقُلْ','قال','lam'),('تَقُلْ','قال','la'),('يَنَمْ','نام','lam'),('يَكُنْ','كان','lam'),('يَعُدْ','عاد','lam'),
 ('يَبْقَ','بقي','lam'),('يَرَ','راي','lam'),('يَمْشِ','مشي','lam'),('يَدْعُ','دعا','lam'),('يَجْرِ','جري','lam'),('يَنْتَهِ','انتهي','lam'),
 ('يَشْتَرِ','اشتري','lam'),('يُعْطِ','اعطي','lam'),('يَسْتَطِعْ','استطاع','lam'),('يُرِدْ','اراد','lam'),('يَخَفْ','خاف','lam'),
 ('يَقُمْ','قام','lam'),('يَزُرْ','زار','lam'),('يَبِعْ','باع','lam'),('يَزَلْ','زال','lam'),('يَعِشْ','عاش','lam'),('يَمُتْ','مات','lam'),
 ('يَجِدْ','وجد','lam'),('يَصِلْ','وصل','lam'),('يَقِفْ','وقف','lam'),('يَضَعْ','وضع','lam'),
 ('قُلْ','قال','imp'),('نَمْ','نام','imp'),('اِمْشِ','مشي','imp'),('اِبْقَ','بقي','imp'),('أَعْطِ','اعطي','imp'),('كُنْ','كان','imp'),('قُمْ','قام','imp'),('عُدْ','عاد','imp'),('زُرْ','زار','imp'),('خُذْ','اخذ','imp'),('كُلْ','اكل','imp'),('قِفْ','وقف','imp'),('ضَعْ','وضع','imp'),
 # opposite cases
 ('أَرْضَ','ارض','OPP idafa'),('أَرْضٌ','ارض','OPP'),('أَقَلَّ','اقل','OPP'),('أَعَدَّ','اعد','OPP'),('يَقِلُّ','قل','OPP'),('حَلَّ','حل','OPP'),('تِنِس','تنس','OPP'),('يَعُدُّ','عد','OPP'),('يَحِلُّ','حل','OPP'),('كُلُّ','كل','OPP'),('كُلَّ','كل','OPP'),('عَدَّ','عد','OPP'),('قُمْتُ','قام','OPP full'),('يَبْقَى','بقي','OPP full'),
]
def run(surface, strict):
    p = LemmaMatchProvenance()
    i = lookup_lemma_id(surface, lk, p, strict_fallback=strict)
    return i, p
print('== TRACE (vocalized default | vocalized strict | bare default | bare strict)')
score = Counter()
for surf, exp, note in CASES:
    bare = strip_diacritics(surf)
    out = []
    for s, strict in ((surf, False), (surf, True), (bare, False), (bare, True)):
        i, p = run(s, strict)
        hb = normalize_arabic(L[i].lemma_ar_bare) if i in L else None
        ok = hb == exp
        tag = 'OK' if ok else ('tie' if p.homograph_tie and any(normalize_arabic(L[a].lemma_ar_bare) == exp for a in p.tied_lemma_ids if a in L) else 'X')
        score[(('opp' if note.startswith('OPP') else 'short'), ('voc' if s == surf else 'bare'), ('strict' if strict else 'default'), tag)] += 1
        out.append(f"{tag} {g(i)} <{p.layer}/{p.key_source}/{p.decided_by}{'/TIE' if p.homograph_tie else ''} alts={len(p.alternatives)}>")
    exists = [i for i, l in L.items() if normalize_arabic(l.lemma_ar_bare) == exp and not l.canonical_lemma_id]
    print(f"\n{surf} ({note}) expect {exp} rows={[g(i) for i in exists][:4]}")
    for lab, o in zip(('voc/def', 'voc/strict', 'bare/def', 'bare/strict'), out): print('   ', lab, o)
print('\n== SCORE'); 
for k in sorted(score): print(k, score[k])

print('\n== forms_json key census for verbs')
kc = Counter(); nverbs = 0
for l in L.values():
    if l.pos == 'verb' and not l.canonical_lemma_id:
        nverbs += 1
        for k in (l.forms_json or {}): kc[k] += 1
print(nverbs, kc.most_common(30))

print('\n== CENSUS: short forms the lookup lacks or gives to another lemma')
def nb(v): return normalize_alef(sv.strip_punctuation(sv.strip_tatweel(strip_diacritics(v.strip()))))
stat = Counter(); ex = defaultdict(list)
for l in L.values():
    if l.pos != 'verb' or l.canonical_lemma_id or not isinstance(l.forms_json, dict): continue
    pres = l.forms_json.get('present')
    if not isinstance(pres, str) or not pres.strip(): continue
    pb = nb(pres); past = normalize_arabic(l.lemma_ar_bare)
    stored = {k: nb(v) for k, v in l.forms_json.items() if isinstance(v, str) and v.strip() and k.startswith(('present','past','imperative'))}
    kinds = {}
    for f in _final_weak_verb_forms(past, stored):
        if f in {p + pb[1:-1] for p in 'ياتن'}: kinds[f] = 'final-weak'
    if len(pb) >= 4 and pb[-2] in 'اوي' and len(past) >= 3 and past[-2] == 'ا':
        for p in 'ياتن': kinds[p + pb[1:-2] + pb[-1]] = 'hollow'
        kinds[pb[1:-2] + pb[-1]] = 'hollow-imp'
    for f, kind in kinds.items():
        owner = lk.get(f)
        coll = [i for i, _ in (lk.collisions.get(f) or [])]
        if owner is None: s = 'free'
        elif owner == l.lemma_id: s = 'own'
        elif l.lemma_id in coll: s = 'sibling'
        else: s = 'other:' + lk.key_sources.get(f, '?')
        stat[(kind, s)] += 1
        if s.startswith('other') and len(ex[(kind, s)]) < 25: ex[(kind, s)].append(f"{f}: {l.lemma_ar} vs {g(owner)}")
for k in sorted(stat): print(k, stat[k])
for k, v in ex.items():
    print(k); [print('   ', x) for x in v]
db.rollback()
