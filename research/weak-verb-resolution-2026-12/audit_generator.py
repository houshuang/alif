"""Audit the shortened-form generator against a database snapshot and CAMeL.

Usage (from backend/, read-only):
    PYTHONPATH=. python ../research/weak-verb-resolution-2026-12/audit_generator.py SNAPSHOT.db

For every verb with a stored present it builds the jussive forms, lists the
verbs the rules refuse, and asks CAMeL whether each spelling has an analysis
as a jussive of the same verb, with the same vowels.
"""
import json, re, sqlite3, sys
from collections import Counter, defaultdict

from app.services.morphology import analyze_word_camel
from app.services.sentence_validator import normalize_alef, strip_diacritics
from app.services.short_verb_forms import short_verb_forms

MARKS = re.compile("[\u064b-\u0652\u0670]")


def bare(text):
    text = (text or "").replace("\u0671", "ا")
    return normalize_alef(strip_diacritics(re.sub(r"[^\u0621-\u0652\u0670]", "", text)))


def vowels_agree(ours, theirs):
    """No letter carries different marks in the two spellings (sukun optional)."""
    def split(t):
        out = []
        for ch in t:
            if MARKS.match(ch):
                if out and ch != "\u0652":
                    out[-1][1].add(ch)
            else:
                out.append((normalize_alef(ch), set()))
        return out
    a, b = split(ours), split(theirs.replace("\u0671", "ا"))
    if a and b:
        # CAMeL leaves the jussive's last letter unmarked.
        a[-1] = (a[-1][0], set()); b[-1] = (b[-1][0], set())
    if [x for x, _ in a] != [x for x, _ in b]:
        return False
    return all(not ma or not mb or ma == mb for (_, ma), (_, mb) in zip(a, b))


db = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
rows = db.execute(
    "select lemma_id, lemma_ar, lemma_ar_bare, forms_json, gloss_en from lemmas "
    "where pos='verb' and canonical_lemma_id is null"
).fetchall()
stats, skipped, verdicts = Counter(), defaultdict(list), Counter()
problems = defaultdict(list)
keys = defaultdict(set)
for lemma_id, lemma_ar, lemma_bare, forms_json, gloss in rows:
    forms = json.loads(forms_json) if forms_json else {}
    if not isinstance(forms, dict) or not isinstance(forms.get("present"), str):
        stats["no stored present"] += 1
        continue
    result = short_verb_forms(forms["present"], verb_form=forms.get("verb_form"))
    if result.skipped:
        skipped[result.skipped].append(f"{lemma_ar} {forms['present']} [{forms.get('verb_form')}]")
        continue
    if not result.forms:
        stats["not weak"] += 1
        continue
    stats[result.forms[0].family] += 1
    want = bare(lemma_bare or lemma_ar)
    for form in result.forms:
        keys[bare(form.spelling)].add(lemma_id)
        if form.prefix != 'ي':
            continue
        analyses = [a for a in analyze_word_camel(strip_diacritics(form.spelling)) if a.get("pos") == "verb"]
        same = [a for a in analyses if bare(a.get("lex")) == want]
        jussive = [a for a in same if a.get("asp") == "i"]
        if any(vowels_agree(form.spelling, a.get("diac", "")) for a in jussive):
            verdict = "same verb, same vowels"
        elif jussive:
            verdict = "same verb, other vowels"
            problems[verdict].append(f"{lemma_ar} {form.spelling} camel={sorted({a.get('diac') for a in jussive})}")
        elif same:
            verdict = "same verb, not imperfect"
            problems[verdict].append(f"{lemma_ar} {form.spelling} camel={sorted({(a.get('diac'), a.get('asp'), a.get('mod')) for a in same})[:3]}")
        elif analyses:
            verdict = "only other verbs"
            problems[verdict].append(f"{lemma_ar} ({gloss}) {form.spelling} camel={sorted({a.get('lex') for a in analyses})[:4]}")
        else:
            verdict = "no verb analysis"
            problems[verdict].append(f"{lemma_ar} ({gloss}) {form.spelling}")
        verdicts[(form.family, verdict)] += 1

print("VERBS", dict(stats))
for reason, items in skipped.items():
    print(f"SKIPPED: {reason} ({len(items)})")
    for item in items[:60]:
        print("   ", item)
print("FORMS vs CAMeL")
for key in sorted(verdicts):
    print("   ", key, verdicts[key])
for verdict, items in problems.items():
    print(f"{verdict} ({len(items)})")
    for item in items[:45]:
        print("   ", item)
shared = {k: v for k, v in keys.items() if len(v) > 1}
print("distinct spellings", len(keys), "shared by several verbs", len(shared))
