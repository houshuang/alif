# `deploy/`

Versioned server-side configuration. Files here live at fixed paths on the
Hetzner VM (`/opt/...`); they aren't imported by the application, but they
own behavior — when they drift, things break silently.

## Files

| File | Installed at | Owner | Notes |
|---|---|---|---|
| `alif-update-material.sh` | `/opt/alif-update-material.sh` | system crontab | 3-hourly material cron wrapper. Keeps the frequency-core intake running and invokes the bounded Codex-only embedded-story supply controller, and tops up Easy Listening sentences only while the learner uses it (answered within 3 days, fewer than 40 near the level). |
| `alif-walk-daily.sh` | `/opt/alif-walk-daily.sh` | system crontab (`0 4 * * *`) | Daily walk episode. Enables speech generation for its own process only; `generate_walk_episode.py daily` decides whether to run (one per day, none after four unacknowledged episodes). |
| `polyglot/deploy/polyglot-update-material.sh` | `/opt/polyglot-update-material.sh` | system crontab | 3-hourly Polyglot material cron wrapper (offset from Alif's). Five phases per pass, in order: `warm_pages_ahead`, `review_existing_sentences`, `warm_sentence_cache`, `translate_sentences`, `enrich_lemma_philology`. Sets `POLYGLOT_LLM_PROVIDER=codex` / `POLYGLOT_CODEX_MODEL=gpt-5.5` and pins `DATABASE_URL` at polyglot.db. |
| `polyglot/deploy/deploy-polyglot.sh` | (deploy entry, not installed) | run locally | Polyglot Git deploy script: pushes `main`, pulls `origin/main` on the VM, links `/opt/polyglot-update-material.sh`, reinstalls + restarts `polyglot-backend`, health-checks port 3002. |

## How to update

1. Edit the file in this repo and commit to `main`.
2. Run the relevant Git deploy script (`scripts/deploy.sh` for Alif,
   `polyglot/deploy/deploy-polyglot.sh` for Polyglot).
3. The deploy script pulls `origin/main` on the VM and links `/opt/<file>` to
   the checked-out repo copy. Do not `scp` deploy files to production.
4. Optional verify pass: `ssh alif /opt/<file>` and inspect `/var/log/<file basename>.log`.

Don't edit the server copy directly. The 2026-05-13 frequency-core drought
incident (see `research/experiment-log.md`) was diagnosed in part because we
had to re-derive what the server wrapper looked like. The production wrapper
should now always be a symlink to the Git checkout so the deployed state is
recoverable from `main`.

## Why not Ansible / Terraform / Docker?

Personal project, single VM, single user. The deploy footprint is small enough
that Git pull + symlinked versioned wrappers covers the failure modes that
matter (drift, lost edits after reprovision). If the surface grows, revisit.
