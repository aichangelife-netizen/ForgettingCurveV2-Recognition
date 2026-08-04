# Implementation Plan

## Stage 1: Local Foundation

- Create a clean V2 project directory.
- Add a minimal FastAPI backend with `GET /health`.
- Configure SQLAlchemy and SQLite at `backend/forgetting_curve_v2.sqlite3`.
- Enable SQLite foreign keys.
- Add Alembic scaffolding.
- Add backend health tests.
- Add a minimal Next.js App Router frontend.
- Add a frontend API client for backend health.
- Add accessible loading, success, and failure states.
- Add frontend tests, linting, and production build checks.

## Stage 2: Frontend Prototype And Design System

- Add a reusable frontend component layer for app header, page containers, cards, buttons, inputs, status badges, progress bars, task cards, empty states, notices, loading, and error states.
- Add mock frontend services and records for language pairs, study cards, and research participants.
- Build prototype routes for home, participant create, participant resume, dashboard, new experiment, study, waiting, delayed test, and research participants.
- Keep all participant, experiment, task, recall, curve, and language behavior mock-only.
- Do not create database tables or Alembic migrations.
- Do not write participant information to `localStorage`.
- Test no-session home behavior, local validation, mock service loading, vocabulary calculations, disabled invalid experiment creation, study feedback, delayed-test neutrality, research search, and keyboard submission.

## Stage 2.1: Research Drill-Down Prototype

- Refactor research mock data into relational participants, experiments, tasks, curves, and observed points.
- Add participant detail route at `/research/participants/[participantId]`.
- Add experiment detail route at `/research/experiments/[experimentId]`.
- Add table navigation from participant list to participant detail without wrapping table rows in anchors.
- Add task completion tables with calculated accuracy and human-readable durations.
- Add a lightweight responsive SVG curve visualization without a chart dependency.
- Show official curve parameters, observed versus predicted points, and curve version history when available.
- Show insufficient-data messaging when fewer than five completed time points are available.
- Keep research routes isolated from participant `localStorage`.
- Keep this stage frontend mock-only with no backend APIs, SQLAlchemy model changes, SQLite schema changes, or Alembic migrations.

## Stage 3A: Dynamic Multilingual Foundation

- Add SQLAlchemy models for languages, directional language pairs, and vocabulary items.
- Add exactly one Alembic migration after the Stage 1 foundation migration.
- Add database constraints and indexes for normalized language codes, directional pair uniqueness, source-target distinction, foreign keys, and active vocabulary lookup.
- Add idempotent seed creation for example language and language-pair records.
- Add read-only APIs for `/api/languages`, `/api/language-pairs`, and `/api/language-pairs/{language_pair_id}`.
- Add backend services for list, retrieval, active vocabulary counts, and seed creation.
- Add a typed future frontend API client without wiring it into Stage 2 mock prototype pages.
- Preserve Stage 2 and Stage 2.1 frontend mock workflows.
- Do not add participant, experiment, task, learning, delayed recall, or curve persistence.

## Stage 3B: Researcher Management And Vocabulary Import

- Add researcher APIs under `/api/research` for creating and editing languages, directional language pairs, and vocabulary.
- Add typed frontend API clients for Stage 3B while preserving public read clients.
- Add `/research` as the research landing page, with the existing mock participant drill-down preserved at `/research/participants`.
- Add `/research/languages` with create, edit display/native names, and activate/deactivate workflows. Keep `language_code` immutable.
- Add `/research/language-pairs` with create, edit display name, and activate/deactivate workflows. Keep source and target languages immutable after creation.
- Add `/research/vocabulary` with pair selection, active count, search, active/inactive/all filtering, pagination metadata, single-item creation, text correction, and activate/deactivate workflows.
- Add `/research/vocabulary/import` with CSV/JSON file selection, dry-run preview, row-level errors, preview rows, duplicate-policy handling, and final transactional import.
- Use the existing Stage 3A schema and create no new Alembic migration.
- Keep historical records inactive rather than hard-deleting them.
- Use `GET /api/language-pairs?active=true` for `/experiments/new` instead of the Stage 2 mock language-pair service.
- Keep the mock dashboard, study, waiting, delayed-test, participant, and curve pages intact except for shared navigation.
- Keep this as a local-only MVP; add researcher authentication before public deployment.

## Stage 4: Participant Domain Foundation

- Add exactly one Alembic migration after `20260802_0002` for `participants`.
- Add participant records with generated immutable `P-XXXXXXXX` Participant Codes, trimmed Display Names, and timestamps.
- Add `POST /api/participants`, `POST /api/participant-sessions/resume`, and `GET /api/participants/{participant_id}`.
- Keep browser session state client-side only; do not add a server-side browser-session table, password field, or participant deletion route.
- Add typed participant API clients and a browser-only session module using `forgetting_curve_v2_participant_session`.
- Replace prototype create/resume behavior with real API calls and localStorage session writes.
- Add `/participant/switch` for resume another participant, create a new participant, forget this browser session, and cancel back to dashboard.
- Protect `/dashboard` and `/experiments/new` with a localStorage session gate.
- Convert `/dashboard` to a real session-aware empty-state dashboard and preserve the Stage 2 mock dashboard at `/demo/dashboard`.
- Keep `/experiments/new` non-persistent while showing current participant identity and real active language-pair options.
- Keep research routes isolated from participant browser session storage.
- Do not add experiment, task, learning, delayed-recall, attempt, observation, or curve-persistence tables.
- Document that Participant Code alone is not strong authentication and public deployment needs stronger authentication or recovery.

## Stage 5A: Experiment Design And Frozen Assignment

- Add exactly one Alembic migration after `20260802_0003` for `experiments`, `experiment_tasks`, and `experiment_task_items`.
- Add participant-owned experiment drafts with task count, items per task, required random seed, and timestamped status fields.
- Add group-scoped tasks with unique task order and interval seconds per experiment.
- Add frozen task items with one vocabulary item per experiment and ordered assignment per task.
- Enforce one draft or active experiment per participant with service validation and a partial unique index.
- Validate draft designs: 1-10 tasks, 1-100 items per task, positive unique intervals up to 365 days, and no more than 1,000 required vocabulary items.
- Reject inactive languages, inactive language pairs, inactive vocabulary, insufficient active vocabulary, and duplicate nonterminal experiments.
- Activate drafts by transactionally selecting active vocabulary from the exact language pair, deterministically assigning items with separate random namespaces, setting the first task ready, locking the remaining tasks, and freezing assignment timestamps.
- Add `POST /api/participants/{participant_id}/experiments`, `GET /api/participants/{participant_id}/experiments`, `GET /api/participants/{participant_id}/experiments/current`, `GET /api/experiments/{experiment_id}`, `POST /api/experiments/{experiment_id}/activate`, and `POST /api/experiments/{experiment_id}/cancel`.
- Add frontend API clients and real participant-session-gated pages for experiment creation, participant experiment detail, and dashboard experiment history.
- Keep participant-facing experiment summary responses free of vocabulary text and vocabulary item IDs.
- Preserve `/demo/dashboard`, `/tasks/demo/*`, and mock research participant/experiment drill-downs.
- Do not add learning attempts, mastery checks, activation review, delayed recall, observations, notifications, or curve persistence.

## Stage 6: Group-Scoped Learning And Mastery

- Add exactly one Alembic migration after `20260802_0004` for task learning timestamps, frozen task-item text snapshots, mastery counters, and `learning_attempts`.
- Backfill frozen source and canonical target snapshots for existing Stage 5A task items from their assigned vocabulary records.
- Copy vocabulary text snapshots when activating new experiments so later vocabulary corrections do not alter assigned task content.
- Add participant-scoped learning APIs for starting a ready task, reading learning materials, beginning the mastery check, reading the next unmastered item, checking progress, and submitting learning attempts.
- Enforce task ownership, active experiment status, exact frozen assignment counts, one active learning/activation-review task per experiment, and no client-controlled correctness or counters.
- Normalize mastery answers with NFC, trimming, whitespace collapse, and casefolding only. Do not remove accents, strip diacritics, transliterate, or fuzzy-match.
- Require two consecutive correct answers per task item for mastery.
- Transition a task to `activation_review` only after every assigned item is mastered.
- Do not set `due_at`, do not create activation anchors, do not unlock the next task, do not schedule waiting, and do not create delayed-recall observations.
- Add a real participant task route at `/tasks/[taskId]/study` while preserving `/tasks/demo/*`.
- Update dashboard and participant experiment detail pages to link ready and learning tasks to the real study route and show learning progress.

## Stage 7: Activation Review And Waiting Schedules

- Add exactly one Alembic migration after `20260802_0005` for item-level `anchor_at`, `scheduled_at`, `activation_review_order`, and `activation_confirmed_at`.
- Keep the current Stage 6 activation-review task unanchored after migration.
- Add participant-scoped APIs for activation-review materials, item confirmation, and task schedule/status.
- Require explicit confirmation before recording any anchor.
- Use backend server time for anchors and calculate `scheduled_at = anchor_at + task.interval_seconds`.
- Set task `activated_at` once all items are anchored.
- Set task `due_at` to the latest item `scheduled_at`.
- Transition fully anchored tasks to `waiting`.
- Unlock exactly one next locked task to `ready`.
- Add idempotent backend reconciliation for `waiting -> due` based on server time and task `due_at`.
- Call reconciliation from participant-facing experiment and schedule reads.
- Add `/tasks/[taskId]/activation` and `/tasks/[taskId]/waiting`.
- Keep delayed-recall answer submission, observations, notifications, background workers, and curve fitting out of Stage 7.

## Stage 8: Delayed Recall

- Add exactly one Alembic migration after `20260802_0006` for `delayed_recall_attempts`.
- Store one delayed-recall attempt per experiment task item with experiment/task/task-item consistency constraints.
- Preserve item-level `anchor_at` and calculate `actual_retention_seconds` from that item anchor.
- Snapshot planned interval seconds and calculate lateness seconds with backend server time.
- Reuse conservative Stage 6 answer normalization: NFC, trim, whitespace collapse, and casefold only.
- Add participant-scoped delayed-test APIs for start, progress, next prompt, attempt submission, and aggregate results.
- Start delayed tests only from due tasks, set `testing_started_at` once, and resume deterministic first-unanswered prompts.
- Keep active delayed-test responses free of correctness, canonical answers, normalized canonical answers, hints, and per-item result details.
- Complete a task after every assigned item has exactly one delayed attempt.
- Complete an experiment after every task is completed.
- Add `/tasks/[taskId]/test` while preserving `/tasks/demo/test`.
- Update waiting, experiment detail, and dashboard routes for due/testing/completed delayed-test states.
- Keep notifications, email, background workers, external schedulers, curve fitting, and curve-model persistence out of Stage 8.

## Stage 9: Personal Curve Fitting

- Add exactly one Alembic migration after `20260803_0007` for `curve_models`, `curve_model_attempts`, and `curve_observed_points`.
- Fit `R(t) = exp[-(t/T)^c]` with fixed `b = 1`, positive `T`, and positive `c`.
- Use Bernoulli maximum likelihood over item-level delayed-recall observations with actual retention seconds.
- Use planned intervals only for eligibility, grouping, and reporting.
- Scope curve versions by participant plus directional language pair.
- Store append-only versions with unique participant/language-pair/version and one official curve per trigger experiment.
- Persist exact included delayed-recall attempt membership for each curve version.
- Persist aggregate observed points with observed retention rate and model-predicted retention rate.
- Require at least five completed time points, five distinct planned intervals, complete attempt sets, positive actual retention times, valid fitting attempts, and mixed correct/incorrect observations.
- Return structured insufficient-data responses and create no model when eligibility fails.
- Reject non-finite, failed, or unconverged optimizer results without partial rows.
- Add explicit participant-scoped APIs for curve eligibility, curve fitting, curve list, latest curve, and curve detail.
- Add `/curves` and `/curves/[curveId]`.
- Update completed experiment detail pages with explicit Generate Personal Curve, insufficient-data messaging, and View Personal Curve when already generated.
- Update dashboard and participant header navigation for curves.
- Keep notifications, workers, external schedulers, hosted services, and researcher authentication out of Stage 9.

## Stage 10A: Real Research Participant And Experiment Drill-Downs

- Replace `/research/participants`, `/research/participants/[participantId]`, and `/research/experiments/[experimentId]` mock data with real read-only APIs under `/api/research`.
- Add participant pagination, search by Internal ID, Display Name, and Participant Code, latest-status filtering, experiment/task counts, language-pair summaries, curve counts, and latest curve metadata.
- Add participant detail summaries with scoped real experiments and curve versions grouped by directional language pair.
- Add experiment detail summaries with real task order, learning-attempt counts, delayed-recall counts, delayed accuracy, valid/excluded observations, actual-retention statistics, lateness statistics, official curve presentation, observed points, and no-curve eligibility reasons.
- Keep research GET endpoints read-only: no data creation, repair, deletion, curve fitting, or participant-session access.
- Keep research responses free of raw user answers, canonical target answers, normalized canonical answers, vocabulary item IDs, and individual item correctness.
- Do not add an Alembic migration; reuse Stage 1-9 tables.
- Keep notifications, workers, external schedulers, hosted services, and researcher authentication out of Stage 10A.

## Final Stage: Local Research CSV Exports And Runbook

- Add `GET /api/research/exports/delayed-recall.csv` with one row per delayed-recall attempt.
- Add `GET /api/research/exports/learning-attempts.csv` with one row per learning attempt.
- Generate CSV with Python's standard `csv` module, UTF-8 BOM, ISO 8601 timestamps, empty fields for nulls, and `true`/`false` booleans.
- Support backend database filters for `participant_id`, `experiment_id`, `language_pair_id`, and delayed-recall `valid_only`.
- Enforce a documented 100,000-row local export limit and return a structured error when exceeded.
- Keep delayed-recall exports free of canonical target snapshots.
- Allow canonical snapshots in learning exports because learning mode already provides feedback.
- Document that learning export item counters are current snapshots, not reconstructed historical values.
- Add `/research` download actions for both full-dataset exports with privacy warning, loading, success, and error states.
- Keep export links out of participant-mode pages and keep research export actions isolated from participant `localStorage`.
- Add final local experiment runbook and update product, data model, design, README, and implementation docs.
- Do not add migrations, tables, authentication, filtering dashboards, uploads, raw-record editing, or data repair workflows.

## Post-Completion Cleanup: Official Vocabulary And Smoke Data

- Add official vocabulary CSVs under `backend/data/vocabulary/` for French, German, Japanese, Korean, Simplified Chinese, and Spanish to English.
- Add `uv run python -m app.scripts.prepare_official_experiment_data` as the single idempotent operator command.
- Resolve official language pairs by normalized source and target language codes.
- Populate each official active pair to exactly 100 active vocabulary items without deleting or rewriting existing active items.
- Deactivate only the identifiable Stage 9 smoke language pair and preserve all linked historical records.
- Keep inactive smoke data available to research/history views while excluding it from active public pair selection.
- Update `/experiments/new` to show exact active vocabulary availability and shortage feedback.
- Render participant-facing language-pair labels from nested source and target language display names.
- Add regression tests for smoke-pair cleanup, idempotent official vocabulary population, duplicate CSV detection, pair-code resolution, Unicode preservation, and frontend availability feedback.
- Do not create migrations, schema changes, uploads, authentication, Git metadata, or V1 edits.

## Future

- Add researcher authentication and authorization before any public research deployment.
- Add participant authentication stronger than Participant Code alone.
- Add notification or scheduling workers only after the local MVP is stable.
