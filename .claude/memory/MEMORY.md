# Memory

Index of durable memories — one line per file in this directory, grouped by intent. **Always-loaded project rules live in `CLAUDE.md`, not here.** Orientation at start of work: `docs/scheduling-system.md` (word lifecycle + all constants), `research/README.md` (research read-order), `research/experiment-log.md` (append-only lab notebook, newest-first), `IDEAS.md` (master idea list). North-star metric: genuinely-known words growing week over week.

## Working process & preferences (how to work)
- [Calculation before simulation](feedback_calculation_before_simulation.md) — lead with the back-of-envelope projection; offer targeted sims only for its shakiest inputs. User pushed back twice on hours-long sweeps (2026-07-14).
- [PR self-review & merge without asking](feedback_pr_self_review_merge.md) — own the full PR lifecycle; self-review IS the gate; never pause for merge approval. Deploy is a separate decision.
- [Check prior work before pipeline fixes](feedback_check_prior_work_first.md) — for long-iterated areas: `git log -3mo` + grep IDEAS/scripts-catalog/experiment-log + `ls scripts/` BEFORE drafting. CLAUDE.md Rule #14.
- [Verify before recommending](feedback_verify_before_recommending.md) — check crontab before "you should run X"; check denominator symmetry before quoting a ratio.
- [Understand the system before concluding from metrics](feedback_understand_system_before_concluding.md) — read the service that emits the events before headline claims; stock before flow; reconcile with the user's felt experience at event level. (2026-06-10 "north-star collapse" misread; direct user feedback.)
- [Ask before changing design decisions](feedback_ask_before_changing.md) — don't alter intentional architecture (e.g. API-vs-CLI for chat speed) without asking first.
- [Prefer in-session work over `claude -p`](feedback_in_session_vs_cli_subprocess.md) — for transforms I can do directly (vocalize/translate/align/classify), write the output myself; don't delegate to a subprocess.
- [Don't trust bg-task exit 0 alone](feedback_bg_task_exit_code_misleading.md) — tail the output even on "passing" notifications.
- [Prefer focused sessions](feedback_focused_sessions.md) — multi-feature sessions repeatedly blow the context window; split 4+-part tasks.
- [Parallel sessions share the checkout](feedback_parallel_sessions_shared_checkout.md) — another session's `git checkout main` can silently move HEAD off your feature branch; verify `git branch --show-current` in the same command as every commit/push.
- [DB query gotchas](feedback_db_queries.md) — read `docs/data-model.md` before ad-hoc scripts; key table/column name traps.
- [Be the Arabic judge](feedback_be_the_arabic_judge.md) — Stian doesn't speak Arabic: never ask him to rule on glosses; gate + measure + apply automatically.
- [OTA publish from a worktree](feedback_ota_publish_worktree.md) — never pull `main` inside the publish worktree; it desyncs the primary checkout.
- [gh CLI / Go-binary TLS error in sandbox](feedback_gh_sandbox_tls.md) — `OSStatus -26276` = sandbox blocking trustd; retry with `dangerouslyDisableSandbox: true`.

## Deploy & ops (how to ship safely)
- [macOS sim/compute perf gotchas](reference_macos_sim_perf_gotchas.md) — background shells run darwinbg/niced (E-cores); SQLite cache must exceed DB size; `sample <pid>` before theorizing; launchctl for session-surviving jobs.
- [Fast pytest is hermetic (provider guard)](reference_local_tests_make_real_llm_calls.md) — since 2026-09-18 the fast suite makes zero provider calls; a red BACKSTOP line means a new provider path bypassed `tests/provider_guard.py`.
- [Always deploy from main](feedback_always_deploy_from_main.md) — verify server branch + HEAD commit + the actual effect, not just `systemctl is-active`.
- [Frontend deploy needs Metro cache cleared](feedback_expo_metro_cache_deploy.md) — a bare `restart alif-expo` serves a stale bundle; `rm -rf /tmp/metro-* …` first.
- [Don't scp files into the server working tree](feedback_no_scp_to_server_workdir.md) — untracked files block `git pull`, then restart runs stale code silently.
- [Local DBs are stale — fetch prod for analysis](feedback_polyglot_local_db_stale.md) — local alif.db/polyglot.db are dev copies; real review data lives on prod (`ssh alif`).
- [Backups & restore](reference_backups.md) — server cron 6h + local `scripts/backup.sh` + GFS retention; back up before any manual data change.
- [Server Claude CLI token](reference_server_claude_token.md) — token line commented out since 2026-11-25 (weekly limit), server uses its stored login; how to swap back.
- [Deploy & LLM gotchas](reference_deployment_gotchas.md) — valid model IDs, alembic-on-fresh-DB, `.env` key names, TTS model.
- [Activity logging](reference_activity_logging.md) — batch scripts + manual Claude actions log to ActivityLog; event-type list + the manual CLI command.

## Alif — learning-engine rules & gotchas
- [Target & collateral words are equal](feedback_target_collateral_equal.md) — no distinction for credit, learning, or intro cards. Repeated user feedback.
- ["New word I already know" = warm root sibling, not a bug](feedback_warm_sibling_intro_by_design.md) — verb vs masdar are separate lemmas; check `root_id` + per-lemma `total_encounters` before assuming the `sentence_selector.py:2146` bookkeeping bug. By design; user left as-is 2026-06-05.
- [System-wide caps belong at the chokepoint](feedback_intro_cap_chokepoint.md) — put caps inside `start_acquisition()`, not in one caller that others bypass.
- [Intro-card overload (fixed)](feedback_intro_card_overload.md) — interleave intros among sentences, dynamic cap; never front-load.
- [Never weaken the same_lemma gate](feedback_dont_weaken_same_lemma_gate.md) — intentional hardening (8+ commits); I keep trying to "fix" it. It is not broken.
- [Verification-cutoff bumps orphan pre-cutoff sentences](feedback_stale_verification_gate_orphans.md) — after bumping `MAPPING_VERIFICATION_MIN_AT`, run a manual `reverify_all_active_sentences` sweep.
- [Due-coverage deficit recurs](feedback_due_coverage_deficit_recurs.md) — known words lose their only sentence; refill `(due ∩ cohort) − reviewable` via `batch_generate_material`.
- [No book sentences for acquiring lemmas](feedback_no_book_sentences_for_acquiring.md) — textbook fallback is too hard for Box-1 words; skip rather than serve. (Alif + Polyglot.)
- [Lemma-deletion scripts must enumerate inbound FKs](feedback_lemma_deletion_fks.md) — `ReviewLog.lemma_id` NOT NULL + 6 nullable FKs; grep `ForeignKey("lemmas.lemma_id")` first.
- [Use json_schema= not json_mode for CLI](feedback_json_schema_cli.md) — old parser silently dropped Sonnet's answers and fell back to weak API Haiku.
- [Confusion-capture feature live](feedback_cluster_detection_limit.md) — `confusion_captures` table + picker (PR #167); analysis after ≥50 captures.

## Alif — Arabic NLP gotchas
- [NULL frequency rank ≠ rare](reference_frequency_rank_coverage.md) — a path bug left 1,700 lemmas unranked 2026-03-31→09-18; check rank coverage (and whether the backfill ran) before any rarity analysis or rule.
- [Display headword must be citation form](feedback_display_headword_citation_form.md) — `lemma_ar` (card display) needs no ال + singular; scans leak surface forms (الْكَهْف, آثَار). Guard in `finalize_new_lemmas` strips al- safely; plurals logged for review. Caught 2026-06-13.
- [CAMeL MLE feminine ة → 3ms_poss misread](feedback_camel_mle_fem_ta_marbuta_misread.md) — any LLM gate over CAMeL MLE output must warn about this; 22/33 false "valid" canonicals.
- [Quran dagger-alef (U+0670) strip-order bug](feedback_quran_dagger_alef_normalization.md) — normalize before stripping or خَٰلِدُونَ collapses to the name Khaldūn. PR #186.
- [Text→lemma mapping: reuse the hardened path](feedback_text_to_lemma_hardened_path.md) — for any Arabic-text→lemma scan use `build_comprehensive_lemma_lookup`+`lookup_lemma` and classify by the RESOLVED lemma's `word_category`/`_is_function_word`, never surface-only. Ref impl: `scripts/reading_readiness.py`. (Surface-only fw check leaked بعضهم→بعض; caught 2026-06-03.)
- [Mapping-check rejections = lemma metadata first](reference_lemma_pos_feeds_verifier.md) — wrong `pos`/gloss on a lemma rejects correct sentences; read `mapping_corrections_*.jsonl` before blaming the writer or missing words.
- [Quran frequency track (islamic source)](project_quran_frequency_track.md) — `islamic_rank` from the committed QAC v0.4 file via `quran_frequency.py`; rebuild the core after deploy to populate it. NOT from QuranicVerseWord (dead end). Classical track = no-go. PR #195.

## Polyglot — rules & gotchas
- [Polyglot mirrors Alif's design & code](feedback_polyglot_mirror_alif.md) — read Alif's equivalent file FIRST; divergence needs a specific Greek/Latin reason.
- [Typography: EB Garamond, never italic](feedback_polyglot_typography_eb_garamond.md) — reference fonts by registered constant (EBGaramond_400Regular); wrong name = silent Georgia fallback.
- ["Network failed" on iOS = client session transition](feedback_polyglot_network_failed_prefetch.md) — not backend; grep `session_fetch` telemetry (PR #185) FIRST.
- [regloss/runon apply globs stale checkpoint shards](feedback_polyglot_regloss_stale_checkpoints.md) — old shards sort after + override fresh verdicts; move them aside before apply.
- [Latin LatinCy homograph mis-lemmatization](feedback_polyglot_latin_homograph_override.md) — fix at `la.py` `_LEMMA_OVERRIDES` keyed on LatinCy's own tag; "surface→>1 lemma" is discovery, not fix, signal.
- [Page-resplit gotchas](feedback_polyglot_resplit_gotchas.md) — null `page_id` on inactive sentences too; polyglot `log_activity` signature ≠ Alif's.
- [Validator: PageWord/SentenceWord = forms_json equivalent](feedback_polyglot_validator_forms_json_equivalent.md) — augment known forms with observed surface→lemma rows when LatinCy mis-lemmatizes.
- [review_log mixes scaffold-confirmations & real recall](reference_polyglot_review_event_classes.md) — filter `fsrs_log_json.scaffold_confirmation` before any retention/curve analysis.
- [Progress metrics = verified words, not activity](feedback_progress_metrics_verified_not_activity.md) — lead with verified word counts; exclude scaffold_confirmation from recall accuracy. (Cross-app principle.)
- [Codex CLI is free (like Claude Max)](feedback_codex_cli_free.md) — default to Codex for Polyglot LLM work; choose on speed/quality not cost. Alif stays Claude-CLI-primary.
- [Audit a "translation" complaint = check glosses too](feedback_audit_translation_check_glosses_too.md) — check BOTH `sentences.translation_en` AND `lemmas.gloss_en` (the lookup-card surface).

## Active / in-flight projects
- [Easy Listening ladder (LIVE 2026-12-04, Listen tab)](project_listening_ladder.md) — firm-word sentences, difficulty model, 80% by-ear target; manual supply top-up; too_hard retires a sentence.
- [Hear first (LIVE 2026-12-04)](project_hear_first.md) — speaker toggle in reading review, Reveal by tap, free Edge voice; readout via `audio_first` timing tag.
- [Smooth navigation (LIVE OTA 2026-12-02, readout ~12-09)](project_smooth_navigation.md) — memory-first offline store; reserve fills only in background (Stian chose option B); check card_shown perf timings.
- [Cap churn fix (LIVE 2026-12-01, readout ~12-08)](project_cap_churn_fix.md) — pool pinned at 2,000 cap → 1,754 sentences retired unshown in 14 d; Step 0 now retires unshowable (reading-support) sentences first; re-measure generation vs use.
- [Snap word sheet + gloss safety (backend LIVE 2026-11-26)](project_snap_word_sheet.md) — missed-word card + reasons in Snap, general glosses on Add, 24 imported words repaired; OTA, background page parsing and translation-first still open.
- [Stack word panel + word cards (LIVE; meanings v2 2026-11-27)](project_word_cards.md) — derivation chain, set phrases, forms, meanings (most common first) in the dock and on the intro card; meaning-varied sentences parked by Stian.
- [Book-frequency steering (LIVE 2026-11-25)](project_book_frequency.md) — Stian's goal: all high-frequency book words firm and fast, band by band; what is live, baseline, readouts 12-09 / 12-23, agreed next steps (missing lemmas, participle split, speed measure, ACTFL test).
- [Walk + bridge episodes (LIVE 2026-11-21, feedback pending)](project_walk_episodes.md) — daily two-host audio from firm words, private feed, cron with a stop rule; bridge episodes wrap authentic recordings; open questions to Stian and the readout plan.
- [Missed-word recovery (LIVE 2026-11-20; phrase trial ended early 2026-11-25)](project_missed_word_recovery.md) — reserved cards for open misses and acquiring words, retry queue v4, phrase follow-ups now for every miss; red-word naming on; verb-tense phrase trial `verb_phrase_forms_v1` RUNNING (readout ~late Jan 2027); interval-restore trial and FSRS refit advised against; experiment-log entry "2026-11-25 (2)".
- [Generation changes 18–19 Nov 2026 (measurement OPEN)](project_generation_changes_nov_2026.md) — dense cards, GPT writer, lemma repair, language-only judge; review-side check due after 2026-11-23, plan in experiment-log entry "2026-11-19 (5)".
- [Codex routing on prod (ON since 2026-11-26)](project_codex_switched_off.md) — where the provider switches live (.env + crontab prefixes); how to switch off when the Codex login dies.
- [Dialect Lines tab (LIVE 2026-11-20, first use pending)](project_dialect_lines.md) — Layl episodes + Egyptian clips as single lines grouped by expression; content in ~/Dropbox/Arabic/dialect-lines, recording/ASR pipeline and keys.
- [Egyptian Clips in the app (ACTIVE, paused 2026-11-08)](project_egyptian_clips.md) — 🔴 "TikTok/clips/Egyptian" → read this first: state, next step, handoff path, how to add clips. Stian is testing at 0.5×/0.6×.
- [Pre-read (LIVE since 2026-11-16)](project_preread.md) — photographed pages → automatic word/name prep + sense check; how to inspect a batch; restart kills sentence gen.
- [Novel sprint 2026 (PAUSED 2026-11-18)](project_novel_sprint_2026.md) — learner reads other books via Snap/pre-read; targets retired; keep `ALIF_NOVEL_SPRINT=1` (it carries the 8/day intake budget).
- [Lemma decomposition audit](project_lemma_decomposition_audit.md) — 🟡 Phase 1 + Phase 2 steps 1–4c + 6 done; steps 7 (re-gloss ت.ر.ك #305) + 8 (Quran spot-check) OPEN.
- [Polyglot Latin live](project_polyglot_latin_live.md) — shipped 2026-05-25 (PR #140); LatinCy + LLPSI/Roma Aeterna seed + Eutropius reader.
- [Polyglot Latin picker exhaustion](project_polyglot_latin_picker_exhaustion.md) — diagnosed 2026-05-26; open levers (Coverage Reader / warm-on-intake / raise per-pass target). Revisit when more Latin lemmas due.
- [Bookify Arabic](project_bookify_arabic.md) — reading-aid PDF tool; Kalila dove chapter shipped; hand-binding rebuild needs unmerged branch `sh/bookify-regloss-wip` (keep it).
- [Spanish Pilot](project_spanish_pilot.md) — standalone Norwegian-Spanish UX prototype; separate SQLite/systemd/port 3100; NO English in UI.
- [Hindawi corpus import](project_corpus_import.md) — 10,781 sentences from 166 children's books; sentence-only; on-demand translation via cron step A2.
- [Bookifier ↔ discover glossary](project_bookifier_discover_glossary.md) — Bookifier uses /api/discover as a glossary service (include_oov + selection=distinctive); dialect/vulgar words addable with register/dialect persisted. PRs #199/#200. Bulk adds: add-batch = straight-to-Box-1 route; bare-form homograph trap fixed by sense gate PR #219 (2026-07-21) — always send gloss+pos, check sense_rerouted_from.

## Done / archived (low recurrence)
- [Box-1 starvation bug (fixed)](project_box1_starvation_bug.md) — NEVER_REVIEWED_BOOST (5.0x) in `sentence_selector.py`.
- [Dirty lemma cleanup (done)](project_dirty_lemma_cleanup.md) — LLM-powered cleanup in `import_quality.py`; 41 cleaned.
- [Batch sentence generation](project_batch_sentence_generation.md) — 15 words in 2 CLI calls (~4s/word); also fixed gemini defaults + same-lemma kill + GPT-5.2 fallback.
- [Clitic-leftover audit (done)](project_clitic_my_leftover_audit.md) — 95 lemmas, 88 cleaned; `cleanup_clitic_leftovers.py`.
- [Mapping correction pipeline](project_mapping_correction_review.md) — verify+correct via Claude Haiku CLI; operational.
- [Claude CLI migration lesson](project_llm_cli_monitoring.md) — committed-locally ≠ deployed; push-before-deploy.
- [Learner review 2026-04-05](project_learner_review_2026_04_05.md) — 1,279 FSRS words, 91.3% retention; pipeline deficit + textbook backlog-gate finding.
- [Voice cloning & TTS](project_voice_cloning.md) — PVC/IVC voice IDs, ظ/ض issue, PVC multi-step API.
- [Podcast system](project_podcast_system.md) — passive listening, 6 format variants, segment caching.
- [iOS EAS build gotchas](project_ios_dev_build_gotchas.md) — ATS arbitrary-loads, icon source HTMLs, CgBI PNGs fine, Apple PLA blocks. Since 2026-07-15 iOS = standalone preview build + expo-updates OTA (flow in CLAUDE.md).

## Reference
- [User's Arabic learning goal](user_arabic_learning_goal.md) — classical-literature breadth (Quran, commentaries, medieval poetry), not just MSA. The product's north-star intention.
- [Arabic educational reference pages](reference_arabic_educational_pages.md) — index of 4 standalone HTML pages (function words, ligatures, Quranic marks, fonts) in research/.
- [History + PKM research / Petrarca](reference_history_pkm_research.md) — 12 historians' PKM tools; Petrarca integration plan.
- [Architecture notes](reference_architecture_notes.md) — 🔴 incl. the CRITICAL SQLite naive-datetime pitfall (3 prod crashes); FSRS stability floor; import dedup; hamza.
- [ElevenLabs credits are limited](feedback_elevenlabs_credits.md) — ask before test runs; a 2026-12-05 voice screen used half the month's credits
