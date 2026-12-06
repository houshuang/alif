"""The single definition of a "known word", shared by every screen that shows the count."""

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import UserLemmaKnowledge

# FSRS review state. "learning" words have just left the acquisition boxes and
# have not yet passed an FSRS review; screens show them as their own stage.
KNOWN_WORD_STATES = ("known",)


def count_known_words(db: Session) -> int:
    return (
        db.query(func.count(UserLemmaKnowledge.id))
        .filter(UserLemmaKnowledge.knowledge_state.in_(KNOWN_WORD_STATES))
        .scalar() or 0
    )
