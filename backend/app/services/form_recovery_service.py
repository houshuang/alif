"""Token-isolated morphology/tashkeel recovery.

This ledger is deliberately subordinate to canonical scheduling.  It never
creates a card or due date; it records which running form needs representation
inside sentences that are already eligible for scheduled work.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from app.services.confusion_service import (
    classify_surface_morphology,
    normalize_surface_form,
)
from app.services.fsrs_service import parse_json_column
from app.services.sentence_validator import strip_diacritics

if TYPE_CHECKING:
    from app.models import Lemma, ReviewLog, UserLemmaKnowledge, WordReviewEvidence


FORM_RECOVERY_KEY = "__form_recovery_v1"
FORM_RECOVERY_VERSION = "form_recovery_v1"
FORM_RECOVERY_REQUIRED_SUCCESSES = 2
FORM_RECOVERY_CAUSES = {"unfamiliar_form", "missing_tashkeel"}


def form_family(surface: str, lemma: "Lemma | None") -> dict[str, Any] | None:
    """Return a stable, diacritic-aware family for a non-citation surface."""
    morphology = classify_surface_morphology(surface, lemma)
    if not morphology:
        return None
    category = morphology.get("category")
    form_key = morphology.get("form_key")
    return {
        "category": category,
        "form_key": form_key,
        "family_key": f"{category}:{form_key or '-'}",
    }


def is_meaningful_form_failure(surface: str, lemma: "Lemma | None") -> bool:
    """Exclude citation identity and article-only variation from protection."""
    return form_family(surface, lemma) is not None


def _state(knowledge: "UserLemmaKnowledge") -> tuple[dict, dict, list[dict]]:
    # JSON columns do not notice nested in-place mutation. Work on a deep copy
    # so assigning the finished ledger always produces a detectable old/new
    # value, including citation-form tashkeel episodes with no variant stats.
    stats = deepcopy(parse_json_column(knowledge.variant_stats_json))
    if not isinstance(stats, dict):
        stats = {}
    state = dict(stats.get(FORM_RECOVERY_KEY) or {})
    state.setdefault("version", FORM_RECOVERY_VERSION)
    episodes = [dict(ep) for ep in state.get("episodes") or []]
    state["episodes"] = episodes
    return stats, state, episodes


def _episode_key(row: dict, family: dict | None) -> str:
    causes = "+".join(sorted(row["causes"]))
    normalized = normalize_surface_form(row["surface_form"])
    family_key = family["family_key"] if family else "tashkeel"
    return f"{normalized}|{family_key}|{causes}"


def matches_episode_form(surface: str, episode: dict, lemma: "Lemma | None") -> str | None:
    """"exact", "family" or None: whether a surface shows the episode's form.

    A leading و/ف does not change the form. A family without a form key
    ("some present tense", "some inflection") is too broad to prove anything:
    reading يشاهد says nothing about أشاهد.
    """
    normalized = normalize_surface_form(surface)
    wanted = episode.get("normalized_surface") or ""
    if normalized == wanted or any(
        normalized == prefix + wanted or wanted == prefix + normalized for prefix in "وف"
    ):
        return "exact"
    if not episode.get("form_key"):
        return None
    family = form_family(surface, lemma)
    if family and family.get("family_key") == episode.get("family_key"):
        return "family"
    return None


def _matches_episode(row: dict, episode: dict, lemma: "Lemma | None") -> bool:
    if matches_episode_form(row["surface_form"], episode, lemma) is None:
        return False
    if "missing_tashkeel" in set(episode.get("causes") or []):
        # A success only demonstrates recovery from missing marks when those
        # marks were actually hidden on the judged front.
        return bool(
            strip_diacritics(row["surface_form"]) != row["surface_form"]
            and not row["front_initial_tashkeel_visible"]
        )
    return True


def _credit_success(
    episode: dict,
    row: dict,
    lemma: "Lemma | None",
    review_log_id: int | None,
    client_review_id: str | None,
    at: datetime,
) -> bool:
    """Add one green token to an open episode; close it at the required count."""
    if row["rating"] != 3 or not _matches_episode(row, episode, lemma):
        return False
    successes = episode.setdefault("successes", [])
    # Repeated occurrences inside one passage/sentence are one proof.
    if any(success.get("sentence_id") == row["sentence_id"] for success in successes):
        return False
    successes.append({
        "review_log_id": review_log_id,
        "client_review_id": client_review_id,
        "sentence_word_id": row["sentence_word_id"],
        "sentence_id": row["sentence_id"],
        "surface_form": row["surface_form"],
        "at": at.isoformat(),
    })
    if len(successes) >= int(
        episode.get("required_successes") or FORM_RECOVERY_REQUIRED_SUCCESSES
    ):
        episode["status"] = "resolved"
        episode["resolved_at"] = at.isoformat()
    return True


def _save(knowledge: "UserLemmaKnowledge", stats: dict, state: dict, episodes: list[dict]) -> None:
    state["episodes"] = episodes
    stats[FORM_RECOVERY_KEY] = state
    knowledge.variant_stats_json = stats


def open_form_episode_from_reading(
    knowledge: "UserLemmaKnowledge",
    lemma: "Lemma",
    *,
    surface: str,
    sentence_ar: str | None,
    source: str,
    now: datetime,
) -> bool:
    """Open an episode for a form missed in reading outside review (a paper page).

    Like a protected review failure it leaves the word's schedule alone. Returns
    False when the same form is already open.
    """
    stats, state, episodes = _state(knowledge)
    family = form_family(surface, lemma)
    key = _episode_key({"causes": ["unfamiliar_form"], "surface_form": surface}, family)
    if any(e.get("episode_key") == key and e.get("status") == "open" for e in episodes):
        return False
    episodes.append({
        "episode_key": key,
        "status": "open",
        "surface_form": surface,
        "normalized_surface": normalize_surface_form(surface),
        "family_key": family["family_key"] if family else None,
        "category": family["category"] if family else None,
        "form_key": family["form_key"] if family else None,
        "causes": ["unfamiliar_form"],
        "required_successes": FORM_RECOVERY_REQUIRED_SUCCESSES,
        "triggers": [{"source": source, "sentence_ar": sentence_ar, "at": now.isoformat()}],
        "successes": [],
        "opened_at": now.isoformat(),
        "last_trigger_at": now.isoformat(),
    })
    _save(knowledge, stats, state, episodes)
    return True


def recount_form_recovery(
    knowledge: "UserLemmaKnowledge",
    lemma: "Lemma | None",
    evidence: list["WordReviewEvidence"],
) -> int:
    """Credit stored green tokens that live processing skipped. Idempotent."""
    stats, state, episodes = _state(knowledge)
    added = 0
    for item in sorted(evidence, key=lambda e: (e.created_at, e.sentence_word_id)):
        at = item.created_at
        if at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        row = {
            "rating": item.rating,
            "surface_form": item.surface_form,
            "sentence_id": item.sentence_id,
            "sentence_word_id": item.sentence_word_id,
            "front_initial_tashkeel_visible": item.front_initial_tashkeel_visible,
        }
        for episode in episodes:
            if episode.get("status") != "open":
                continue
            if at <= datetime.fromisoformat(episode["opened_at"]):
                continue
            if any(t.get("client_review_id") == item.client_review_id for t in episode["triggers"]):
                continue
            added += _credit_success(
                episode, row, lemma, item.review_log_id, item.client_review_id, at
            )
    if added:
        _save(knowledge, stats, state, episodes)
    return added


def process_form_recovery_review(
    *,
    knowledge: "UserLemmaKnowledge",
    lemma: "Lemma | None",
    rows: list[dict],
    protected: bool,
    review_log: "ReviewLog | None",
    client_review_id: str | None,
    now: datetime,
) -> None:
    """Open protected failures and credit later token-level green outcomes.

    ``review_log`` is None for a clean reading of a strong, not-due word
    (exposure only): it has no review row but still proves the form was read.
    """
    if not rows:
        return
    review_log_id = review_log.id if review_log is not None else None
    stats, state, episodes = _state(knowledge)
    changed = False

    if protected and review_log_id is not None:
        for row in rows:
            if row["rating"] >= 3 or not set(row["causes"]) <= FORM_RECOVERY_CAUSES:
                continue
            family = form_family(row["surface_form"], lemma)
            key = _episode_key(row, family)
            episode = next(
                (
                    ep for ep in reversed(episodes)
                    if ep.get("episode_key") == key and ep.get("status") == "open"
                ),
                None,
            )
            trigger = {
                "review_log_id": review_log_id,
                "client_review_id": client_review_id,
                "sentence_word_id": row["sentence_word_id"],
                "sentence_id": row["sentence_id"],
                "at": now.isoformat(),
                "rating": row["rating"],
            }
            if episode is None:
                episode = {
                    "episode_key": key,
                    "status": "open",
                    "surface_form": row["surface_form"],
                    "normalized_surface": normalize_surface_form(row["surface_form"]),
                    "family_key": family["family_key"] if family else None,
                    "category": family["category"] if family else None,
                    "form_key": family["form_key"] if family else None,
                    "causes": sorted(row["causes"]),
                    "required_successes": FORM_RECOVERY_REQUIRED_SUCCESSES,
                    "triggers": [],
                    "successes": [],
                    "opened_at": now.isoformat(),
                }
                episodes.append(episode)
            if not any(
                existing.get("sentence_word_id") == row["sentence_word_id"]
                and existing.get("review_log_id") == review_log_id
                for existing in episode["triggers"]
            ):
                episode["triggers"].append(trigger)
                episode["last_trigger_at"] = now.isoformat()
                changed = True

    for episode in episodes:
        if episode.get("status") != "open":
            continue
        trigger_review_ids = {
            item.get("review_log_id") for item in episode.get("triggers") or []
        }
        if review_log_id is not None and review_log_id in trigger_review_ids:
            continue
        for row in rows:
            if _credit_success(episode, row, lemma, review_log_id, client_review_id, now):
                changed = True
                break

    if changed:
        state["episodes"] = episodes
        stats[FORM_RECOVERY_KEY] = state
        knowledge.variant_stats_json = stats


def undo_form_recovery_reviews(
    knowledge: "UserLemmaKnowledge",
    deleted_review_ids: set[int],
    client_review_id: str | None = None,
) -> None:
    """Remove trigger/outcome evidence written by an undone review.

    ``client_review_id`` finds successes from exposure-only readings, which have
    no review row.
    """
    if not deleted_review_ids and not client_review_id:
        return
    stats, state, episodes = _state(knowledge)
    if FORM_RECOVERY_KEY not in stats:
        return
    changed = False
    kept: list[dict] = []
    for episode in episodes:
        triggers = [
            item for item in episode.get("triggers") or []
            if item.get("review_log_id") not in deleted_review_ids
        ]
        successes = [
            item for item in episode.get("successes") or []
            if item.get("review_log_id") not in deleted_review_ids
            and not (client_review_id and item.get("client_review_id") == client_review_id)
        ]
        if len(triggers) != len(episode.get("triggers") or []) or len(successes) != len(
            episode.get("successes") or []
        ):
            changed = True
        if not triggers:
            continue
        episode["triggers"] = triggers
        episode["successes"] = successes
        required = int(
            episode.get("required_successes") or FORM_RECOVERY_REQUIRED_SUCCESSES
        )
        if len(successes) < required:
            episode["status"] = "open"
            episode.pop("resolved_at", None)
        kept.append(episode)
    if changed:
        state["episodes"] = kept
        stats[FORM_RECOVERY_KEY] = state
        knowledge.variant_stats_json = stats


def open_form_recovery_episodes(knowledge: "UserLemmaKnowledge") -> list[dict]:
    """Read active episodes without mutating the JSON column."""
    stats = parse_json_column(knowledge.variant_stats_json)
    state = stats.get(FORM_RECOVERY_KEY) if isinstance(stats, dict) else None
    if not isinstance(state, dict) or state.get("version") != FORM_RECOVERY_VERSION:
        return []
    return [
        dict(episode)
        for episode in state.get("episodes") or []
        if episode.get("status") == "open"
    ]


def is_form_recovery_protected_log(review_log: "ReviewLog") -> bool:
    """Whether a product failure was intentionally not a canonical lapse."""
    metadata = parse_json_column(review_log.fsrs_log_json)
    if not isinstance(metadata, dict):
        return False
    return bool(
        metadata.get("form_recovery_policy_version") == FORM_RECOVERY_VERSION
        and metadata.get("form_recovery_protected") is True
    )
