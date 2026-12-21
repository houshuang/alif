#!/usr/bin/env python3
"""Import common Arabic words that the LLM uses as scaffold in sentences.

These words were identified by mining correction_failed logs — the LLM
keeps generating natural sentences using them, but the mapping pipeline
rejects the sentences because the correct lemma isn't in the DB.

Importing them as source="scaffold" lets them serve as valid mapping
targets without forcing them into the learner's review queue.

Usage:
    python scripts/import_scaffold_lemmas.py              # import all
    python scripts/import_scaffold_lemmas.py --dry-run    # preview
    python scripts/import_scaffold_lemmas.py --only فَعَلَ --dry-run
"""

import argparse
import sys
import unicodedata
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal, Base, engine
from app.models import Lemma, Root
from app.services.lemma_quality import run_quality_gates
from app.services.sentence_validator import (
    strip_diacritics,
    normalize_alef,
    resolve_exact_running_text_alias,
    resolve_existing_lemma,
    build_comprehensive_lemma_lookup,
)


def _nfc(text: str) -> str:
    """Return the canonical Unicode identity used for vocalized headwords."""
    return unicodedata.normalize("NFC", text)


# Words mined from correction_failed pipeline logs (2026-03 through 2026-04).
# Each: (diacritized_form, gloss_en, pos)
SCAFFOLD_WORDS = [
    ("أَخِيرًا", "finally, at last", "adv"),
    ("فَضَّلَ", "to prefer", "verb"),
    ("اِحْتَاجَ", "to need, to require", "verb"),
    ("سُرْعَة", "speed, quickness", "noun"),
    ("مُنَاسِب", "suitable, appropriate", "adj"),
    ("صِدْق", "honesty, truthfulness", "noun"),
    ("ضَحِكَ", "to laugh", "verb"),
    ("إِنْسَان", "human being, person", "noun"),
    ("مَاهِر", "skilled, expert", "adj"),
    ("رَأَى", "to see", "verb"),
    ("وُصُول", "arrival", "noun"),
    ("تَرَكَ", "to leave, to abandon", "verb"),
    ("اِكْتِشَاف", "discovery", "noun"),
    ("لَمَّا", "when", "particle"),
    ("مُقْبِل", "next, upcoming", "adj"),
    ("دُخُول", "entry, entering", "noun"),
    ("قَطَعَ", "to cut", "verb"),
    ("مَوْجُود", "present, existing", "adj"),
    ("مَزْرَعَة", "farm", "noun"),
    ("مُغْلَق", "closed", "adj"),
    ("حَلّ", "solution", "noun"),
    ("تَأْكِيد", "confirmation, certainty", "noun"),
    ("ذَهَاب", "going, departure", "noun"),
    ("مُرَاجَعَة", "review, revision", "noun"),
    ("يَمِين", "right (direction)", "noun"),
    ("مَعْرِفَة", "knowledge", "noun"),
    ("خُرُوج", "exit, going out", "noun"),
    ("كَسَرَ", "to break", "verb"),
    ("صَارِم", "strict, firm", "adj"),
    ("سَرِقَة", "theft, robbery", "noun"),
    ("رَحْمَة", "mercy, compassion", "noun"),
    ("نَزَلَ", "to descend, to come down", "verb"),
    ("حُبّ", "love", "noun"),
    ("مَصْنَع", "factory", "noun"),
    ("لَمَسَ", "to touch", "verb"),
    ("مُرْتَاح", "relaxed, comfortable", "adj"),
    ("تَنْظِيف", "cleaning", "noun"),
    ("أَدْرَكَ", "to realize, to perceive", "verb"),
    ("زِيَادَة", "increase", "noun"),
    # 2026-04-17 — from missing_lemma_candidates on fresh Hindawi corpus.
    # طَيْر omitted: maps to existing #2461 طائر by project convention
    # (collective and singular share a lemma via hamza normalization).
    ("قَدِمَ", "to come, to arrive", "verb"),
    ("قَدَّمَ", "to submit, to present", "verb"),
    ("أَخْبَرَ", "to inform, to tell", "verb"),
    ("مِثْل", "like, similar to", "noun"),
    ("قِطّ", "cat", "noun"),
    # 2026-07-29 — reviewed Momo inventory gaps from the PR #232 copied-DB
    # rehearsal. These add dictionary inventory only; they do not seed ULK,
    # remap, prepare, or activate corpus sentences.
    ("كُلِّيّ", "total; overall; all-encompassing", "adj"),
    ("إِلٰه", "god; deity", "noun"),
    ("فَعَلَ", "to do", "verb"),
    # 2026-11-19 — words the dense-sentence writers used that the verifier
    # could not resolve (mapping_corrections_2026-11-18, not_found class).
    ("أَوْضَحَ", "to clarify, to explain", "verb"),
    ("مُعْتَقَد", "belief", "noun"),
    ("لَحْن", "melody, tune", "noun"),
    ("مُشَاهَدَة", "watching, observation", "noun"),
    ("وَجَبَ", "to be necessary", "verb"),
    ("بَنَى", "to build", "verb"),
    ("شَجَاعَة", "courage", "noun"),
    ("رَمْل", "sand", "noun"),
    ("فَضْل", "favor, kindness", "noun"),
    ("نَجَاة", "rescue, salvation", "noun"),
    ("أَوْجَدَ", "to create, to bring into being", "verb"),
    ("جَالِس", "sitting, seated", "adj"),
    # Grammatical words that had no row of their own: إِلَّا resolved to the
    # verb أَلَا, مَنْ to مِن, كَأَنَّ to كَانَ.
    ("إِلَّا", "except, but", "particle"),
    ("مَنْ", "who, whoever", "pron"),
    ("كَأَنَّ", "as if, as though", "particle"),
    # 2026-11-19 — siblings of rows that served both a verb and its noun.
    # fix_form_gloss_conflicts_2026_11_19.py set each shared row to its
    # majority use; these give the other use a row of its own.
    ("حَجْز", "booking, reservation", "noun"),
    ("غَسْل", "washing", "noun"),
    ("فَحْص", "examination, check-up", "noun"),
    ("دَفْع", "payment; pushing", "noun"),
    ("دَعْم", "support", "noun"),
    ("ضَعْف", "weakness", "noun"),
    ("رَفْع", "raising, lifting", "noun"),
    ("تَنَقُّل", "moving about, travel", "noun"),
    ("صَرْصَرَة", "creaking", "noun"),
    ("وَعْد", "promise", "noun"),
    ("شُكْر", "thanks, gratitude", "noun"),
    ("لَوْح", "board, plank", "noun"),
    ("جِلْد", "skin, leather", "noun"),
    ("صُحْبَة", "companionship, company", "noun"),
    ("شَاطِر", "clever, skilled", "adj"),
    ("شَكَّ", "to doubt", "verb"),
    ("طَرِبَ", "to be delighted", "verb"),
    ("خَدَّرَ", "to numb, to anesthetize", "verb"),
    ("غَلَّفَ", "to wrap", "verb"),
    ("غَشَّ", "to cheat, to deceive", "verb"),
    ("عَرَضَ", "to show, to present", "verb"),
    # 2026-12-20: words that had no entry of their own because another row
    # was stored under their letters (fix_resolver_data_2026_12_20.py).
    ("طَعْم", "taste, flavor", "noun"),
    ("نَبَات", "plant; vegetation", "noun"),
    ("سَهْم", "arrow; share (stock)", "noun"),
    ("خَفْض", "lowering, reduction", "noun"),
    ("نَاقَشَ", "to discuss, to debate", "verb"),
]

# Entries that share a bare form with an existing lemma but are a distinct
# lemma (different pattern / sense). Bypasses bare-form dedup, which would
# otherwise block them. Exact diacritized match is still enforced.
# Example: قَدِمَ "to come" vs existing قَدَمَ "to precede" — same bare قدم.
ALLOW_HOMOGRAPH = {
    "نَبَات",   # letters match a stored form of #3171 نَبَّأَ (نَبَّأْتُ without its hamza)
    "قَدِمَ",   # vs #561 قَدَمَ "to precede"
    "قَدَّمَ",  # vs #561 قَدَمَ "to precede"
    "أَخْبَرَ",  # Form IV "inform" vs Form I #975 خَبَرَ "try" — resolver mis-strips أ
    "مِثْل",   # vs #976 مَثَلَ "to resemble"
    "قِطّ",    # vs #490 قَطَّ "to carve"
    "كُلِّيّ",  # resolver over-strips to #452 لـِ "to"
    "إِلٰه",   # resolver over-strips to #441 الْ "the"
    "فَعَلَ",  # verb "to do" vs #207 noun فِعْل "verb"
    # 2026-11-19: the resolver strips a root letter as a clitic, or lands on
    # a derivational sibling that the verifier then rejects as another word.
    "إِنْسَان",  # resolves to #… آنِسَة "Miss"
    "لَمَسَ",    # ل + #1016 مَسَّ
    "لَحْن",     # ل + #2314
    "وَجَبَ",    # و + #1089 جُبّ "cistern"
    "فَضْل",     # ف + #1434 ضَلَّ "to stray"
    "بَنَى",     # #1593 بِنا "about us"
    "أَوْضَحَ",   # Form IV verb vs the comparative of #2096 واضِح
    "أَوْجَدَ",   # Form IV vs #2073 وَجَدَ "to find"
    "مُعْتَقَد",  # noun vs #2250 verb اعْتَقَدَ
    "مُشَاهَدَة", # masdar vs #399 verb شاهَدَ
    "شَجَاعَة",  # noun vs #2193 adj شُجاع
    "نَجَاة",    # noun vs #3477 نَجَّى
    "جَالِس",    # participle vs #1731 verb جَلَسَ
    "إِلَّا",     # vs #691 أَلَا
    "مَنْ",      # vs #154 مِن
    "كَأَنَّ",    # vs #385 كَانَ after alef normalization
    "حَجْز",  # vs verb #2718 حَجَزَ
    "غَسْل",  # vs verb #2448 غَسَلَ
    "فَحْص",  # vs verb #2498 فَحَصَ
    "دَفْع",  # vs verb #2376 دَفَعَ
    "دَعْم",  # vs verb #3040 دَعَمَ
    "ضَعْف",  # vs verb #3312 ضَعُفَ
    "رَفْع",  # vs verb #3934 رَفَعَ
    "تَنَقُّل",  # vs verb #4142 تَنَقَّلَ
    "صَرْصَرَة",  # vs verb #3036 صَرْصَرَ
    "وَعْد",  # vs verb #2470 وَعَدَ
    "شُكْر",  # vs verb #2204 شَكَرَ
    "لَوْح",  # vs verb #2314 لَوَّحَ
    "جِلْد",  # vs verb #2418 جَلَدَ
    "صُحْبَة",  # vs verb #4040 صَحِبَ
    "شَاطِر",  # vs verb #2421 شَاطَرَ
    "شَكَّ",  # vs noun #2721 شَكّ
    "طَرِبَ",  # vs noun #3114 طَرَب
    "خَدَّرَ",  # vs noun #3258 خَدَر
    "غَلَّفَ",  # vs noun #3090 غِلَاف
    "غَشَّ",  # vs noun #3459 غِشّ
    "عَرَضَ",  # vs noun #2486 عَرَض
}

# Roots independently reviewed against the production inventory. Pinning these
# avoids asking enrichment to infer a nisba base or hamza seat and accidentally
# creating duplicate roots such as ك.ل.ي or ا.ل.ه.
SCAFFOLD_ROOTS = {
    "كُلِّيّ": "ك.ل.ل",
    "إِلٰه": "ء.ل.ه",
    "فَعَلَ": "ف.ع.ل",
}


def select_scaffold_words(
    only: list[str] | None = None,
) -> list[tuple[str, str, str]]:
    """Return the exact reviewed subset requested by the operator.

    ``--only`` is deliberately matched against the fully vocalized headword.
    A typo must abort rather than silently falling back to importing the whole
    scaffold list.
    """
    if not only:
        return list(SCAFFOLD_WORDS)

    requested = {_nfc(headword) for headword in only}
    known = {_nfc(arabic) for arabic, _gloss, _pos in SCAFFOLD_WORDS}
    unknown = sorted(requested - known)
    if unknown:
        raise ValueError(
            "unknown --only headword(s): " + ", ".join(unknown)
        )
    return [
        (_nfc(arabic), gloss, pos)
        for arabic, gloss, pos in SCAFFOLD_WORDS
        if _nfc(arabic) in requested
    ]


def _exact_scaffold_mismatches(
    lemma: Lemma,
    *,
    arabic: str,
    bare: str,
    gloss: str,
    pos: str,
    expected_root_id: int | None = None,
) -> list[str]:
    """Describe fields that make an exact display row unsafe to resume."""
    expected = {
        "lemma_ar": arabic,
        "lemma_ar_bare": bare,
        "gloss_en": gloss,
        "pos": pos,
        "source": "scaffold",
        "canonical_lemma_id": None,
    }
    actual = {
        "lemma_ar": _nfc(lemma.lemma_ar),
        "lemma_ar_bare": lemma.lemma_ar_bare,
        "gloss_en": lemma.gloss_en,
        "pos": lemma.pos,
        "source": lemma.source,
        "canonical_lemma_id": lemma.canonical_lemma_id,
    }
    if expected_root_id is not None:
        expected["root_id"] = expected_root_id
        actual["root_id"] = lemma.root_id
    return [
        f"{field}={actual[field]!r} (expected {value!r})"
        for field, value in expected.items()
        if actual[field] != value
    ]


def import_scaffold_words(
    db,
    scaffold_words: list[tuple[str, str, str]],
    *,
    dry_run: bool = False,
    strict_exact: bool = False,
    quality_gate_runner: Callable | None = None,
) -> dict[str, int]:
    """Import a reviewed subset and resume compatible interrupted gate runs.

    New rows are committed before the centralized gates because those gates use
    their own commits and enrichment sessions. An exact compatible row with no
    gate stamp is therefore a resumable interrupted import, not a duplicate.
    """
    quality_gate_runner = quality_gate_runner or run_quality_gates

    try:
        lookup = build_comprehensive_lemma_lookup(db)
        existing_lemmas = db.query(Lemma).all()
        existing_bare = set(
            lemma.lemma_ar_bare for lemma in existing_lemmas
        )
        existing_by_display: dict[str, list[Lemma]] = {}
        for lemma in existing_lemmas:
            existing_by_display.setdefault(_nfc(lemma.lemma_ar), []).append(lemma)
        required_root_names = {
            SCAFFOLD_ROOTS[arabic]
            for raw_arabic, _gloss, _pos in scaffold_words
            if (arabic := _nfc(raw_arabic)) in SCAFFOLD_ROOTS
        }
        roots_by_name = {
            root.root: root
            for root in db.query(Root)
            .filter(Root.root.in_(required_root_names))
            .all()
        }

        imported = 0
        resumed = 0
        skipped = 0
        gate_ids: list[int] = []
        planned: list[tuple[str, str, str, str, Lemma | int | None]] = []

        # Validate and plan the entire request before mutating the database.
        for raw_arabic, gloss, pos in scaffold_words:
            arabic = _nfc(raw_arabic)
            bare = normalize_alef(strip_diacritics(arabic))
            exact_rows = existing_by_display.get(arabic, [])
            required_root = SCAFFOLD_ROOTS.get(arabic)
            root = roots_by_name.get(required_root) if required_root else None

            if len(exact_rows) > 1:
                if strict_exact:
                    ids = ", ".join(str(row.lemma_id) for row in exact_rows)
                    raise ValueError(
                        f"{arabic}: multiple canonically equivalent display "
                        f"rows already exist (lemma IDs {ids})"
                    )
                # Preserve the legacy full-import behavior: any exact display
                # identity skips. A bounded --only run remains fail-closed.
                planned.append(
                    ("duplicate_skip", arabic, gloss, pos, exact_rows[0])
                )
                continue

            if exact_rows:
                exact = exact_rows[0]
                if strict_exact and required_root and root is None:
                    raise ValueError(
                        f"{arabic}: reviewed root {required_root} is missing "
                        "from the root inventory"
                    )
                mismatches = _exact_scaffold_mismatches(
                    exact,
                    arabic=arabic,
                    bare=bare,
                    gloss=gloss,
                    pos=pos,
                    expected_root_id=root.root_id if root else None,
                )
                if mismatches:
                    if strict_exact:
                        raise ValueError(
                            f"{arabic}: exact row #{exact.lemma_id} is not the "
                            "reviewed scaffold entry: " + "; ".join(mismatches)
                        )
                    planned.append(("skip", arabic, gloss, pos, exact))
                elif exact.gates_completed_at is None:
                    planned.append(("resume", arabic, gloss, pos, exact))
                else:
                    planned.append(("skip", arabic, gloss, pos, exact))
                continue

            # This check must precede bare-form dedup and the curated homograph
            # bypass. Exact aliases are governed by their full vocalization:
            # reuse a healthy destination, and fail closed when that
            # destination is missing or ambiguous.
            alias = resolve_exact_running_text_alias(arabic, lookup)
            if alias.applicable:
                action = (
                    "resolve_skip"
                    if alias.lemma_id is not None
                    else "alias_unresolved_skip"
                )
                planned.append((action, arabic, gloss, pos, alias.lemma_id))
                continue

            # Bare-form dedup (default). Bypass for curated homograph entries.
            if arabic not in ALLOW_HOMOGRAPH:
                if normalize_alef(bare) in existing_bare or bare in existing_bare:
                    planned.append(("bare_skip", arabic, gloss, pos, None))
                    continue

                existing = resolve_existing_lemma(bare, lookup)
                if existing:
                    planned.append(
                        ("resolve_skip", arabic, gloss, pos, existing)
                    )
                    continue

            if required_root and root is None:
                raise ValueError(
                    f"{arabic}: reviewed root {required_root} is missing from "
                    "the root inventory"
                )
            planned.append(("import", arabic, gloss, pos, None))

        for action, arabic, gloss, pos, existing in planned:
            bare = normalize_alef(strip_diacritics(arabic))

            if action == "skip":
                assert existing is not None
                suffix = (
                    "already in DB and gated"
                    if existing.gates_completed_at is not None
                    else "already in DB with different metadata"
                )
                print(f"  [skip] {arabic} ({gloss}) — {suffix}")
                skipped += 1
                continue
            if action == "duplicate_skip":
                print(
                    f"  [skip] {arabic} ({gloss}) — canonically equivalent "
                    "display row already in DB"
                )
                skipped += 1
                continue
            if action == "bare_skip":
                print(
                    f"  [skip] {arabic} ({gloss}) — bare collides with "
                    "existing lemma"
                )
                skipped += 1
                continue
            if action == "resolve_skip":
                print(
                    f"  [skip] {arabic} ({gloss}) — resolves to existing "
                    f"#{existing}"
                )
                skipped += 1
                continue
            if action == "alias_unresolved_skip":
                print(
                    f"  [skip] {arabic} ({gloss}) — exact alias destination "
                    "is unavailable or ambiguous"
                )
                skipped += 1
                continue
            if action == "resume":
                assert existing is not None
                print(
                    f"  [resume gates] #{existing.lemma_id} {arabic} — "
                    f"{gloss} [{pos}]"
                )
                resumed += 1
                if not dry_run:
                    gate_ids.append(existing.lemma_id)
                continue

            assert action == "import"
            if dry_run:
                print(f"  [dry-run] {arabic} (bare: {bare}) — {gloss} [{pos}]")
                imported += 1
                continue

            lemma = Lemma(
                lemma_ar=arabic,
                lemma_ar_bare=bare,
                gloss_en=gloss,
                pos=pos,
                source="scaffold",
                root_id=(
                    roots_by_name[SCAFFOLD_ROOTS[arabic]].root_id
                    if arabic in SCAFFOLD_ROOTS
                    else None
                ),
            )
            db.add(lemma)
            db.flush()
            gate_ids.append(lemma.lemma_id)
            imported += 1
            print(f"  [import] #{lemma.lemma_id} {arabic} — {gloss} [{pos}]")

        if gate_ids and not dry_run:
            db.commit()
            print(f"\nRunning quality gates on {len(gate_ids)} lemmas...")
            gates = quality_gate_runner(
                db, gate_ids,
                background_enrich=False,
            )
            db.commit()
            print(f"  Finalized: {gates.get('finalize', {})}")
            print(f"  Variants marked: {gates.get('variants', 0)}")
            print(f"  Stamped: {gates.get('stamped', 0)}")

        print(
            f"\nDone: {imported} imported, {resumed} gate runs resumed, "
            f"{skipped} skipped"
        )
        return {
            "imported": imported,
            "resumed": resumed,
            "skipped": skipped,
        }
    except Exception:
        db.rollback()
        raise


def main():
    parser = argparse.ArgumentParser(description="Import scaffold lemmas")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="VOCALIZED_HEADWORD",
        help=(
            "Import only this exact reviewed headword; repeat for multiple "
            "words. Unknown values abort."
        ),
    )
    args = parser.parse_args()
    try:
        scaffold_words = select_scaffold_words(args.only)
    except ValueError as exc:
        parser.error(str(exc))

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        try:
            import_scaffold_words(
                db,
                scaffold_words,
                dry_run=args.dry_run,
                strict_exact=bool(args.only),
            )
        except ValueError as exc:
            parser.error(str(exc))
    finally:
        db.close()


if __name__ == "__main__":
    main()
