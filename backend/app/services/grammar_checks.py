"""Grammar checks: one Arabic word or sentence, four translations, one grammar point.

The learner grades sentence cards on the core idea of each word, so a misread
person, number, tense or role never shows up in review data. These items ask for
it directly. Scheduling-inert: nothing here reads or writes lemmas, FSRS or
acquisition; an answer is evidence about a grammar category only.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import GrammarCheckAnswer, GrammarCheckItem

CATEGORIES = ("number", "comparative", "person", "role", "tense")
KINDS = ("word", "sentence")
OPTION_COUNT = 4

# Between sentence cards (`due_only`): an item answered right once comes back after a rest,
# and one answered right twice in a row after a long one. Six items answered right on first
# sight were missed on the second in the 18 December 2026 readout.
RIGHT_ONCE_REST_HOURS = 20
RIGHT_TWICE_REST_DAYS = 30

# What to look at, shown once before the first item of a category in a visit.
GUIDES: dict[str, list[str]] = {
    "number": [
        "Two: ـان or ـين on the noun (رجلان, كتابين), ـا on the verb.",
        "Several men: ـون or ـين. Several women: ـات on the noun, ـن on the verb (الطالبات يدرسن).",
        "Many plurals change inside the word: رجال (one: رجل) · كتب (كتاب) · بيوت (بيت) · نساء (امرأة).",
    ],
    "comparative": [
        "أكبر من = bigger than.",
        "أكبر + a noun without ال (أكبر بيت) = the biggest. الأكبر = the biggest one.",
        "أكثر الناس = most people.",
    ],
    "person": [
        "Past, the ending says who: ـت I, you or she · ـنا we · ـوا they · ـتم you (several) · ـن they (women).",
        "Present, the first letter says who: أ I · نـ we · يـ he · تـ she or you.",
        "With an ending as well: يـ…ـون they · تـ…ـون you (several) · تـ…ـين you (one woman).",
        "ـت alone can be I, you or she: a doer named after the verb means she.",
    ],
    "role": [
        "A pronoun attached to a verb is the one it is done to: ـني me · ـنا us · ـك you · ـه him · ـها her · ـهم them.",
        "ـني is always me. ـنا is we on a past verb with no other doer (كتبنا), and us when a doer follows (زارنا جدي).",
        "The doer often comes after the pronoun: سألته أمه = his mother asked him.",
    ],
    "tense": [
        "لم + present form = did not · لن = will not · لا = does not, or do not! · ما + past = did not · ليس = is not.",
        "سـ and سوف = will · كان + present form = used to, was doing · قد + past = has done.",
    ],
}


def validate_item(raw: dict) -> list[str]:
    """Problems with one authored item; the first option is the correct one."""
    problems = []
    if raw.get("category") not in CATEGORIES:
        problems.append(f"unknown category {raw.get('category')!r}")
    if raw.get("kind", "sentence") not in KINDS:
        problems.append(f"unknown kind {raw.get('kind')!r}")
    if not (raw.get("arabic") or "").strip():
        problems.append("no Arabic text")
    options = raw.get("options") or []
    if len(options) != OPTION_COUNT:
        problems.append(f"needs {OPTION_COUNT} options")
    if len({o.strip().lower() for o in options}) != len(options):
        problems.append("two options are the same")
    contrasts = raw.get("contrasts")
    if contrasts is not None and (len(contrasts) != OPTION_COUNT or contrasts[0] is not None):
        problems.append(f"contrasts needs {OPTION_COUNT} entries, the first null")
    return problems


def import_items(db: Session, items: list[dict], batch: str | None = None) -> dict:
    """Store authored items; an item whose Arabic is already stored is updated in place."""
    created = updated = 0
    for raw in items:
        problems = validate_item(raw)
        if problems:
            raise ValueError(f"{raw.get('key') or raw.get('arabic')}: {'; '.join(problems)}")
        row = db.query(GrammarCheckItem).filter(GrammarCheckItem.arabic_text == raw["arabic"]).first()
        if row is None:
            row = GrammarCheckItem(arabic_text=raw["arabic"])
            db.add(row)
            created += 1
        else:
            updated += 1
        row.category = raw["category"]
        row.kind = raw.get("kind", "sentence")
        row.display_text = raw.get("display")
        row.options_json = list(raw["options"])
        row.answer_index = 0
        row.note = raw.get("note")
        row.contrasts_json = raw.get("contrasts")
        row.words_json = raw.get("words")
        row.batch = batch
    db.commit()
    return {"created": created, "updated": updated}


def _last_answers(db: Session) -> dict[int, GrammarCheckAnswer]:
    last: dict[int, GrammarCheckAnswer] = {}
    for answer in db.query(GrammarCheckAnswer).order_by(GrammarCheckAnswer.answered_at, GrammarCheckAnswer.id):
        last[answer.item_id] = answer
    return last


def _due_ids(db: Session, now: datetime) -> set[int]:
    """Answered items that are due again; a never-answered item is due without being listed."""
    history: dict[int, list[GrammarCheckAnswer]] = defaultdict(list)
    for answer in db.query(GrammarCheckAnswer).order_by(GrammarCheckAnswer.answered_at, GrammarCheckAnswer.id):
        history[answer.item_id].append(answer)
    due = set()
    for item_id, answers in history.items():
        last = answers[-1]
        if not last.is_correct:
            due.add(item_id)
            continue
        twice = len(answers) >= 2 and answers[-2].is_correct
        rest = timedelta(days=RIGHT_TWICE_REST_DAYS) if twice else timedelta(hours=RIGHT_ONCE_REST_HOURS)
        if last.answered_at is None or now - last.answered_at >= rest:
            due.add(item_id)
    return due


def item_payload(item: GrammarCheckItem) -> dict:
    return {
        "item_id": item.id,
        "category": item.category,
        "kind": item.kind,
        "arabic": item.arabic_text,
        "display": item.display_text,
        "options": item.options_json,
        "answer_index": item.answer_index,
        "note": item.note,
        "contrasts": item.contrasts_json,
    }


def select_items(
    db: Session,
    limit: int = 10,
    category: str | None = None,
    exclude: set[int] | None = None,
    grouped: bool = False,
    due_only: bool = False,
    now: datetime | None = None,
) -> list[dict]:
    """Items never answered first, then those last answered wrong, then the longest unseen.

    Within each of those groups the categories alternate, so a short run still
    touches every grammar point. With `grouped`, the open items (new or last
    answered wrong) come one category at a time, for practice that starts each
    category with its guide; items last answered right follow, also by category.
    With `due_only`, items resting after a right answer are left out (see `_due_ids`).
    """
    query = db.query(GrammarCheckItem).filter(GrammarCheckItem.retired_at.is_(None))
    if category:
        query = query.filter(GrammarCheckItem.category == category)
    last = _last_answers(db)
    due = _due_ids(db, now or datetime.now(timezone.utc).replace(tzinfo=None)) if due_only else None
    groups: dict[tuple[int, str], list[GrammarCheckItem]] = defaultdict(list)
    for item in query.order_by(GrammarCheckItem.id):
        if exclude and item.id in exclude:
            continue
        if due is not None and item.id in last and item.id not in due:
            continue
        answer = last.get(item.id)
        rank = 0 if answer is None else 1 if not answer.is_correct else 2
        groups[(rank, item.category)].append(item)
    ordered = []
    for (rank, cat), members in groups.items():
        members.sort(key=lambda i: (last[i.id].answered_at if i.id in last else datetime.min, i.id))
        ordered += [((rank, position, cat), item) for position, item in enumerate(members)]
    if grouped:
        ordered.sort(key=lambda pair: (
            pair[0][0] == 2, CATEGORIES.index(pair[0][2]), pair[0][0], pair[0][1]
        ))
    else:
        ordered.sort(key=lambda pair: pair[0])
    return [item_payload(item) for _, item in ordered[:limit]]


def record_answer(
    db: Session,
    item_id: int,
    chosen_index: int,
    response_ms: int | None = None,
    tashkeel_shown: bool = False,
    client_answer_id: str | None = None,
) -> dict:
    item = db.get(GrammarCheckItem, item_id)
    if item is None:
        raise LookupError("Item not found")
    if not 0 <= chosen_index < len(item.options_json):
        raise ValueError("No such option")
    if client_answer_id:
        existing = (
            db.query(GrammarCheckAnswer)
            .filter(GrammarCheckAnswer.client_answer_id == client_answer_id)
            .first()
        )
        if existing is not None:
            return {"is_correct": existing.is_correct, "answer_index": item.answer_index, "duplicate": True}
    is_correct = chosen_index == item.answer_index
    db.add(GrammarCheckAnswer(
        item_id=item_id,
        client_answer_id=client_answer_id,
        answered_at=datetime.now(timezone.utc).replace(tzinfo=None),
        chosen_index=chosen_index,
        is_correct=is_correct,
        tashkeel_shown=tashkeel_shown,
        response_ms=response_ms,
    ))
    db.commit()
    return {"is_correct": is_correct, "answer_index": item.answer_index, "duplicate": False}


def remove_answer(db: Session, client_answer_id: str) -> bool:
    """Take back an answer given by a slip of the finger; the item counts as unanswered again."""
    row = (
        db.query(GrammarCheckAnswer)
        .filter(GrammarCheckAnswer.client_answer_id == client_answer_id)
        .first()
    )
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def export_answers(db: Session) -> list[dict]:
    """Every answer with its item, oldest first, for reading results outside the app."""
    rows = (
        db.query(GrammarCheckAnswer, GrammarCheckItem)
        .join(GrammarCheckItem, GrammarCheckItem.id == GrammarCheckAnswer.item_id)
        .order_by(GrammarCheckAnswer.answered_at, GrammarCheckAnswer.id)
    )
    return [
        {
            "item_id": item.id,
            "category": item.category,
            "arabic": item.arabic_text,
            "chosen": item.options_json[answer.chosen_index],
            "correct_option": item.options_json[item.answer_index],
            "is_correct": answer.is_correct,
            "response_ms": answer.response_ms,
            "tashkeel_shown": answer.tashkeel_shown,
            "answered_at": answer.answered_at.isoformat() if answer.answered_at else None,
        }
        for answer, item in rows
    ]


def summary(db: Session) -> dict:
    """Per category: items, first-answer accuracy and the items currently wrong."""
    items = db.query(GrammarCheckItem).filter(GrammarCheckItem.retired_at.is_(None)).all()
    first: dict[int, GrammarCheckAnswer] = {}
    for answer in db.query(GrammarCheckAnswer).order_by(GrammarCheckAnswer.answered_at, GrammarCheckAnswer.id):
        first.setdefault(answer.item_id, answer)
    last = _last_answers(db)
    out = {}
    for cat in CATEGORIES:
        members = [i for i in items if i.category == cat]
        answered = [i for i in members if i.id in first]
        out[cat] = {
            "items": len(members),
            "answered": len(answered),
            "first_correct": sum(first[i.id].is_correct for i in answered),
            "wrong_now": sum(not last[i.id].is_correct for i in answered),
        }
    return {"categories": out, "answers": db.query(GrammarCheckAnswer).count(), "guides": GUIDES}
