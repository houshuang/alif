"""scripts/resolver_correction_report.py: corrections the resolver still needs."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

from app.services.sentence_validator import build_lemma_lookup

_spec = importlib.util.spec_from_file_location(
    "resolver_correction_report",
    Path(__file__).resolve().parents[1] / "scripts" / "resolver_correction_report.py",
)
report = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(report)


def _lemma(lemma_id, ar, bare, pos, forms=None):
    return SimpleNamespace(lemma_id=lemma_id, lemma_ar=ar, lemma_ar_bare=bare, pos=pos,
                           forms_json=forms)


def test_corrections_are_sorted_into_agrees_and_still_corrected(tmp_path, monkeypatch):
    from app.services import sentence_validator

    monkeypatch.setattr(sentence_validator, "_camel_disambiguate", lambda *a, **k: None,
                        raising=False)
    lemmas = [_lemma(1, "تِنِس", "تنس", "noun"),
              _lemma(2, "نَسِيَ", "نسي", "verb", {"present": "يَنْسَى", "verb_form": "I"}),
              _lemma(3, "كِتَاب", "كتاب", "noun")]
    lookup = build_lemma_lookup(lemmas)
    log = tmp_path / "mapping_corrections_2099-01-01.jsonl"
    rows = [
        # The resolver now reads the shortened verb itself.
        {"sentence_preview": "لَمْ تَنْسَ الكتاب", "corrections": [
            {"position": 1, "correct_lemma_ar": "نسي", "correct_gloss": "to forget"}]},
        # It still reads the book as a book; the check wanted another word.
        {"sentence_preview": "قرأ الكتاب", "corrections": [
            {"position": 1, "correct_lemma_ar": "كتب", "correct_gloss": "to write"}]},
        # A correction that failed to apply is not counted.
        {"sentence_preview": "قرأ الكتاب", "failure_reasons": {"1": "not_found"}, "corrections": [
            {"position": 1, "correct_lemma_ar": "كتب", "correct_gloss": "to write"}]},
    ]
    log.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows))

    outcomes, pairs = report.classify(
        report.read_corrections(days=36500 * 2, log_dir=tmp_path), lookup,
        {lem.lemma_id: lem.lemma_ar_bare for lem in lemmas})

    assert outcomes == {"resolver now agrees": 1, "still corrected": 1}
    assert list(pairs) == [("كتاب", "كتب")]
