#!/usr/bin/env bash
# Versioned material cron wrapper.
#
# Installed at /opt/alif-update-material.sh on the Hetzner VM as a symlink to
# /opt/alif/deploy/alif-update-material.sh by scripts/deploy.sh; invoked every
# 3 hours via the system crontab:
#
#     30 */3 * * * /opt/alif-update-material.sh >> /var/log/alif-update-material.log 2>&1
#
# Wraps five passes per run, in order:
#   1. rotate stale sentences
#   2. update_material.py in maintenance-only mode (no Step A generation)
#   3. refill the due-coverage deficit (R4, 2026-06-16)
#   4. maintain a selectable supply of embedded short stories
#   5. write word-panel cards for the next words (enrich_word_cards.py)
#   6. top up Easy Listening sentences, only while the learner uses it
#
# The material_jobs queue (plan/work) was retired 2026-06-16: it never drained
# (a rescue-word flood starved everything else — ~3 jobs done/week against ~70
# enqueued/day), while warm_sentence_cache (live, post-session) already does the
# bulk generation. refill_due_deficit.py closes the one hole neither covered:
# FSRS-due known/learning/lapsed words outside the focus cohort with zero
# reviewable sentences. See research/experiment-log.md 2026-06-16.
#
# Update procedure: commit to main, then run scripts/deploy.sh.
# Then verify with a dry-run pass:
#   ssh alif /opt/alif-update-material.sh
#
# Intro supply chain — IMPORTANT
# ------------------------------
# After the 2026-05-12 cost consolidation, several update_material.py steps
# became opt-in via env vars (default off in code) to prevent runaway Claude
# spend. The cron is the one place we DO want them on, because that's the
# only path that refills the high-frequency lemma pool. Without these flags,
# `frequency_core_intake` doesn't run and intros drop to a trickle once
# top-1000 is exhausted (the bug diagnosed 2026-05-13 — see
# research/experiment-log.md). Override per-env via systemd or shell exports
# before invocation if you ever need to dial back.

set -u

LOG="${ALIF_MATERIAL_CRON_LOG:-/var/log/alif-update-material.log}"
TIMESTAMP="$(date +"%Y-%m-%d %H:%M:%S")"
WORKDIR="${ALIF_BACKEND_DIR:-/opt/alif/backend}"
VENV="${ALIF_PYTHON:-$WORKDIR/.venv/bin/python3}"
PYTHONPATH_VALUE="${PYTHONPATH:-/opt/limbic}"

MAINTENANCE_TIMEOUT_SECONDS="${ALIF_MATERIAL_MAINTENANCE_TIMEOUT_SECONDS:-900}"
DEFICIT_REFILL_TIMEOUT_SECONDS="${ALIF_DEFICIT_REFILL_TIMEOUT_SECONDS:-1200}"
DEFICIT_REFILL_BUDGET="${ALIF_DEFICIT_REFILL_BUDGET:-30}"
SHORT_STORY_TIMEOUT_SECONDS="${ALIF_SHORT_STORY_TIMEOUT_SECONDS:-1800}"
SHORT_STORY_CRON_BUDGET="${ALIF_SHORT_STORY_CRON_BUDGET:-1}"
SHORT_STORY_MIN_SELECTABLE="${ALIF_SHORT_STORY_MIN_SELECTABLE:-6}"
WORD_CARD_TIMEOUT_SECONDS="${ALIF_WORD_CARD_TIMEOUT_SECONDS:-3600}"
WORD_CARD_LIMIT="${ALIF_WORD_CARD_LIMIT:-120}"
LISTENING_TIMEOUT_SECONDS="${ALIF_LISTENING_TIMEOUT_SECONDS:-1200}"

# Intro supply chain — keep on by default in the cron context. The values are
# still overridable from the environment (systemd Environment= or shell export
# before the cron line). See the header note above for the back-story.
export ALIF_RUN_CRON_PREGENERATION="${ALIF_RUN_CRON_PREGENERATION:-1}"
export ALIF_RUN_CRON_LEMMA_ENRICHMENT="${ALIF_RUN_CRON_LEMMA_ENRICHMENT:-1}"
export ALIF_FREQ_CORE_INTAKE_MAX_RANK="${ALIF_FREQ_CORE_INTAKE_MAX_RANK:-3000}"
export ALIF_FREQ_CORE_INTAKE_LIMIT="${ALIF_FREQ_CORE_INTAKE_LIMIT:-10}"
# The API receives these through /opt/alif/.env, while root's cron does not
# load the systemd EnvironmentFile. Pin cron to the same shared credentials so
# story generation cannot silently fall back to an unauthenticated ~/.codex.
export CODEX_HOME="${CODEX_HOME:-/opt/alif/.codex}"
export ALIF_CODEX_HOME="${ALIF_CODEX_HOME:-$CODEX_HOME}"

export PYTHONUNBUFFERED=1

run_phase() {
  local name="$1"
  shift
  echo "[$TIMESTAMP] Starting $name" >> "$LOG"
  (
    cd "$WORKDIR" &&
      PYTHONPATH="$PYTHONPATH_VALUE" "$@"
  ) >> "$LOG" 2>&1
  local status=$?
  if [ "$status" -ne 0 ]; then
    echo "[$TIMESTAMP] $name exited with status $status" >> "$LOG"
  fi
  return "$status"
}

echo "[$TIMESTAMP] Material cron start" >> "$LOG"

run_phase "rotate_stale_sentences.py" "$VENV" scripts/rotate_stale_sentences.py

run_phase "update_material.py maintenance-only" timeout "$MAINTENANCE_TIMEOUT_SECONDS" \
  "$VENV" scripts/update_material.py --limit 50 --skip-audio --max-step-a-sentences 0

run_phase "refill_due_deficit.py" env ALIF_DEFICIT_REFILL_BUDGET="$DEFICIT_REFILL_BUDGET" \
  timeout "$DEFICIT_REFILL_TIMEOUT_SECONDS" \
  "$VENV" scripts/refill_due_deficit.py

run_phase "maintain_short_story_supply.py" \
  env ALIF_SHORT_STORY_CRON_BUDGET="$SHORT_STORY_CRON_BUDGET" \
  ALIF_SHORT_STORY_MIN_SELECTABLE="$SHORT_STORY_MIN_SELECTABLE" \
  timeout "$SHORT_STORY_TIMEOUT_SECONDS" \
  "$VENV" scripts/maintain_short_story_supply.py

# Word-panel cards (derivation chain, form glosses, set phrases), most useful
# words first; 120 words per run (8 per model call) fills the active vocabulary in about a week.
run_phase "enrich_word_cards.py" timeout "$WORD_CARD_TIMEOUT_SECONDS" \
  "$VENV" scripts/enrich_word_cards.py --limit "$WORD_CARD_LIMIT"

# Easy Listening: writes only when a ladder card was answered in the last 3 days and fewer
# than 40 unheard sentences sit near the learner's level (learner decision, 2026-12-04).
run_phase "generate_listening_sentences.py" timeout "$LISTENING_TIMEOUT_SECONDS" \
  "$VENV" scripts/generate_listening_sentences.py --if-used-days 3 --if-below 40 --count 80

echo "[$TIMESTAMP] Material cron done" >> "$LOG"
echo "---" >> "$LOG"
