"""Listening Ladder API: cards near the learner's listening level, their audio, and review evidence.

Scheduling-inert: see app/services/listening_ladder.py.
"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ListeningItem
from app.services import listening_ladder as ladder
from app.services.tts import TTSError, listening_generate_and_cache

router = APIRouter(prefix="/api/listening-ladder", tags=["listening-ladder"])


class ListeningReviewIn(BaseModel):
    item_id: int
    outcome: Literal["ear", "ear_checked", "partial", "text", "none", "too_hard"]
    rate: int
    replays: int = Field(default=0, ge=0, le=100)
    missed_lemma_ids: list[int] = Field(default_factory=list, max_length=40)
    response_ms: int | None = Field(default=None, ge=0, le=3_600_000)
    client_review_id: str | None = Field(default=None, max_length=64)
    style: Literal["full", "spoken"] = "full"
    odd_sound: bool = False


@router.get("/next")
def next_cards(limit: int = Query(5, ge=1, le=20), exclude: list[int] = Query(default=[]), db: Session = Depends(get_db)):
    out = ladder.select_cards(db, limit=limit, exclude=set(exclude))
    for card in out["cards"]:
        card["audio_url"] = f"/api/listening-ladder/audio/{card['item_id']}?rate={card['rate']}&style={card['style']}"
    return out


@router.get("/audio/{item_id}")
async def card_audio(
    item_id: int,
    rate: int = Query(ladder.RATES[0]),
    style: str = Query("full"),
    db: Session = Depends(get_db),
):
    if rate not in ladder.RATES or style not in ladder.STYLES:
        raise HTTPException(status_code=400, detail="Unknown rate or style")
    item = db.get(ListeningItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    text = ladder.speech_text(item, style)
    db.close()  # the voice call can take seconds; hold no session meanwhile
    try:
        path = await listening_generate_and_cache(text, rate=f"{rate:+d}%")
    except TTSError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    return FileResponse(path, media_type="audio/mpeg")


@router.post("/review")
def submit_review(body: ListeningReviewIn, db: Session = Depends(get_db)):
    try:
        out = ladder.record_review(
            db, item_id=body.item_id, outcome=body.outcome, rate=body.rate, replays=body.replays,
            missed_lemma_ids=body.missed_lemma_ids, response_ms=body.response_ms,
            client_review_id=body.client_review_id, style=body.style, odd_sound=body.odd_sound,
        )
    except LookupError:
        raise HTTPException(status_code=404, detail="Item not found")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return out


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    return ladder.stats(db)
