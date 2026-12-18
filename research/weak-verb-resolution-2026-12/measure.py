"""Read-only: how stored and fresh links treat shortened weak verbs."""
import sys; sys.path.insert(0,'/opt/alif/backend')
from collections import Counter, defaultdict
from app.database import SessionLocal
from app.models import *
from app.services.sentence_validator import normalize_arabic, build_comprehensive_lemma_lookup, lookup_lemma_id, strip_diacritics
db=SessionLocal()
W=set('ويىا'); norm=lambda s:normalize_arabic(s)
L={l.lemma_id:l for l in db.query(Lemma).all()}
exp=defaultdict(set)
for l in L.values():
    if l.pos!='verb' or not l.root or l.canonical_lemma_id: continue
    r=[norm(x) for x in l.root.root.split('.')]
    if len(r)!=3: continue
    b=norm(l.lemma_ar_bare or l.lemma_ar)
    k=l.knowledge.knowledge_state if getattr(l,'knowledge',None) else None
    if len(b)==3 and (r[1] in W) and r[2] not in W:
        for p in 'ياتن': exp[p+r[0]+r[2]].add(l.lemma_id)
    if len(b)==3 and r[2] in W and r[0] not in 'وي':
        for p in 'ياتن': exp[p+r[0]+r[1]].add(l.lemma_id)
print('verbs forms',len(exp))
rows=db.query(SentenceWord,Sentence).join(Sentence,Sentence.id==SentenceWord.sentence_id).filter(Sentence.is_active==True).order_by(SentenceWord.sentence_id,SentenceWord.position).all()
lk=build_comprehensive_lemma_lookup(db)
NEG={'لم','ولم','فلم','لا','ولا','فلا'}
prev=None;st=Counter();bad=Counter();fr=Counter();fbad=Counter();sents=set()
for sw,s in rows:
    p=prev if prev and prev.sentence_id==sw.sentence_id else None; prev=sw
    if not p or norm(p.surface_form).strip('،.:«»!؟') not in NEG: continue
    n=norm(sw.surface_form).strip('،.:«»!؟')
    if n not in exp: continue
    ids=exp[n]; ok=sw.lemma_id in ids; st['ok' if ok else 'other']+=1
    g=lambda i:(L[i].lemma_ar+' '+(L[i].gloss_en or '')[:22]) if i in L else 'NONE'
    if not ok: bad[(p.surface_form,sw.surface_form,g(sw.lemma_id),'/'.join(L[i].lemma_ar for i in ids))]+=1; sents.add(s.id)
    f=lookup_lemma_id(sw.surface_form,lk); fr['ok' if f in ids else 'other']+=1
    if f not in ids: fbad[(sw.surface_form,g(f),'/'.join(L[i].lemma_ar for i in ids))]+=1
print('STORED after lam/la',st,'sentences',len(sents))
for k,v in bad.most_common(40): print(v,*k,sep=' | ')
print('FRESH resolver',fr)
for k,v in fbad.most_common(40): print(v,*k,sep=' | ')
db.rollback()
