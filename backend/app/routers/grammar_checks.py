"""Grammar checks API: items with four translations, answers and a test page.

Scheduling-inert: see app/services/grammar_checks.py.
"""
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.services import grammar_checks as checks
from app.services.interaction_logger import log_interaction

router = APIRouter(prefix="/api/grammar-checks", tags=["grammar-checks"])

_PAGE = Path(__file__).with_name("grammar_checks_page.html")

Category = Literal["number", "comparative", "person", "role", "tense"]


class GrammarAnswerIn(BaseModel):
    item_id: int
    chosen_index: int = Field(ge=0, le=3)
    response_ms: int | None = Field(default=None, ge=0, le=3_600_000)
    tashkeel_shown: bool = False
    client_answer_id: str | None = Field(default=None, max_length=64)


@router.get("/next")
def next_items(
    limit: int = Query(10, ge=1, le=60),
    category: Category | None = None,
    exclude: list[int] = Query(default=[]),
    grouped: bool = False,
    due: bool = False,
    db: Session = Depends(get_db),
):
    return {"items": checks.select_items(
        db, limit=limit, category=category, exclude=set(exclude), grouped=grouped, due_only=due
    )}


@router.post("/answer")
def answer(body: GrammarAnswerIn, db: Session = Depends(get_db)):
    try:
        result = checks.record_answer(
            db,
            body.item_id,
            body.chosen_index,
            response_ms=body.response_ms,
            tashkeel_shown=body.tashkeel_shown,
            client_answer_id=body.client_answer_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not result["duplicate"]:
        log_interaction(
            event="grammar_check",
            response_ms=body.response_ms,
            context=f"grammar_check_item:{body.item_id}",
            chosen_index=body.chosen_index,
            is_correct=result["is_correct"],
            tashkeel_shown=body.tashkeel_shown,
        )
    return result


class GrammarUndoIn(BaseModel):
    client_answer_id: str = Field(min_length=1, max_length=64)


@router.post("/answer/undo")
def undo_answer(body: GrammarUndoIn, db: Session = Depends(get_db)):
    removed = checks.remove_answer(db, body.client_answer_id)
    if removed:
        log_interaction(event="grammar_check_undo", context=f"client_answer_id:{body.client_answer_id}")
    return {"removed": removed}


@router.get("/export")
def export(db: Session = Depends(get_db)):
    return {"answers": checks.export_answers(db)}


@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    return checks.summary(db)


@router.get("/page", response_class=HTMLResponse)
def page():
    return HTMLResponse(_PAGE.read_text(encoding="utf-8"))
