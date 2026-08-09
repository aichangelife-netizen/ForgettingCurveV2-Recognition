# Product Spec

## Purpose

ForgettingCurve V2 will support multilingual personal forgetting-curve research. It is independent from V1 and begins with a clean local foundation.

## Stage 2 Prototype Scope

Stage 2 uses mock frontend data only. It does not save participants, create experiments, write browser session state, call real participant APIs, or change the SQLite schema.

The prototype demonstrates:

- no-session home actions;
- participant creation and resume form validation;
- a participant dashboard with static task states;
- a mock experiment design screen;
- one-card-at-a-time study;
- delayed-test response recording without feedback;
- read-only research participant search.

Stage 2.1 extends the prototype with read-only researcher drill-downs:

- participant rows navigate to participant details;
- participant details summarize participant identity, experiment counts, active language pairs, curve counts, latest status, and experiment rows;
- experiment details show task completion records, official curve details when available, observed versus predicted points, and curve version history;
- missing participant or experiment IDs show researcher-facing not-found states.

## Stage 3A Backend Scope

Stage 3A adds real backend persistence for dynamic multilingual foundations only:

- languages as database records;
- directional language pairs as database records;
- vocabulary items owned by one language pair;
- read-only APIs for languages and language pairs;
- available active vocabulary counts;
- idempotent example seed data.

Stage 2 and Stage 2.1 frontend mock workflows remain in place and are not replaced by backend data in this stage.

## Stage 3B Researcher Management Scope

Stage 3B adds real researcher management for the Stage 3A multilingual tables:

- create and update languages through `/api/research/languages`;
- create and update directional language pairs through `/api/research/language-pairs`;
- list, search, create, correct, activate, and deactivate vocabulary through `/api/research/vocabulary`;
- dry-run and execute vocabulary imports through `/api/research/vocabulary/import`;
- manage the same data through `/research/languages`, `/research/language-pairs`, `/research/vocabulary`, and `/research/vocabulary/import`.

No hard-delete workflow is provided. Inactive records remain readable for history and are excluded from new public active-pair workflows where appropriate.

This remains a local-only MVP without researcher authentication. Researcher write routes must be protected with authentication and authorization before public deployment.

## Stage 4 Participant Scope

Stage 4 adds real participant creation, participant-code resume, and browser-only current participant sessions:

- create participants through `POST /api/participants`;
- resume by Participant Code through `POST /api/participant-sessions/resume`;
- retrieve a participant by ID through `GET /api/participants/{participant_id}`;
- store the current participant in browser `localStorage`;
- clear the browser session without deleting database data;
- protect `/dashboard` and `/experiments/new` behind a valid browser session.

No server-side browser-session table, password field, experiment table, task table, observation table, or curve-persistence table exists in this stage.

## Stage 5A Experiment Scope

Stage 5A adds real experiment drafts, group-scoped tasks, and frozen vocabulary assignment:

- create participant-owned experiment drafts through `POST /api/participants/{participant_id}/experiments`;
- list participant experiments and retrieve the current draft or active experiment;
- retrieve participant-facing experiment details without vocabulary text or vocabulary item IDs;
- activate a draft to transactionally freeze vocabulary assignment and task item order;
- cancel draft or active experiments while preserving existing tasks and frozen assignments.

Experiment statuses are `draft`, `active`, `completed`, and `cancelled`. Stage 5A supports only `draft -> active`, `draft -> cancelled`, and `active -> cancelled`; completion is reserved for later task workflows.

Task statuses include `locked`, `ready`, `learning`, `activation_review`, `waiting`, `due`, `testing`, and `completed`. Stage 5A creates tasks as locked drafts, then sets only the first task to ready during activation while keeping remaining tasks locked.

Vocabulary assignment is frozen at activation time using active vocabulary from the exact language pair. Inactive languages, inactive language pairs, and inactive vocabulary are rejected for new activation. Each vocabulary item may appear at most once within a single experiment.

Stage 5A does not add learning attempts, mastery checks, activation review, delayed recall, observations, notifications, fitted curve persistence, or participant-facing task content APIs.

## Stage 6 Learning And Mastery Scope

Stage 6 adds real participant-facing learning for the frozen task assignments created in Stage 5A:

- start a ready task through `POST /api/participants/{participant_id}/tasks/{task_id}/start`;
- retrieve frozen task learning materials through `GET /api/participants/{participant_id}/tasks/{task_id}/learning/materials`;
- mark the study pass complete and begin mastery through `POST /api/participants/{participant_id}/tasks/{task_id}/learning/begin-check`;
- retrieve the next unmastered prompt through `GET /api/participants/{participant_id}/tasks/{task_id}/learning/next`;
- submit mastery answers through `POST /api/participants/{participant_id}/tasks/{task_id}/learning/attempts`;
- record immutable learning-attempt rows and server-owned item counters;
- move a task from `ready` to `learning`, then to `activation_review` after all assigned items are mastered.

Learning materials and mastery prompts use task-item text snapshots frozen at activation time. Participant-facing experiment summaries still expose only counts and task progress, not vocabulary item IDs.

Mastery is a four-alternative recognition task with an "I don't remember" option. The four alternatives contain the canonical target answer plus three unique distractors sampled from other target answers in the same task. The "I don't remember" response is separate from the four alternatives and is not a fifth alternative. Mastery requires two consecutive correct recognition answers for each assigned item. Answer comparison normalizes Unicode to NFC, trims leading and trailing whitespace, collapses internal whitespace, and casefolds text. It does not remove accents or diacritics, transliterate scripts, strip punctuation, or apply fuzzy matching.

Stage 6 deliberately does not implement activation anchors, waiting schedules, delayed recall, notification scheduling, observed retention points, curve fitting, or experiment completion. Moving a task to `activation_review` does not set `due_at`, does not unlock the next task, and does not start the retention interval.

## Stage 7 Activation Review And Scheduling Scope

Stage 7 adds the real transition from `activation_review` to `waiting` to `due`:

- retrieve activation-review materials through `GET /api/participants/{participant_id}/tasks/{task_id}/activation-review`;
- confirm one activation-review item through `POST /api/participants/{participant_id}/tasks/{task_id}/activation-review/confirm`;
- retrieve task schedule status through `GET /api/participants/{participant_id}/tasks/{task_id}/schedule`;
- record item-level `anchor_at`, `scheduled_at`, `activation_review_order`, and `activation_confirmed_at`;
- transition a fully anchored task to `waiting`;
- set task-level `activated_at` and `due_at`;
- unlock exactly one next locked task to `ready`;
- reconcile `waiting -> due` during participant-facing backend reads when server time reaches task `due_at`.

Mastery completion is not the retention anchor. It only makes activation review available. The retention interval starts for each item only when the participant explicitly confirms that item during activation review.

Item-level anchors matter because review confirmations can happen seconds apart. Future actual retention must be calculated from each item's own `anchor_at`, not from the group-level task timestamp. Task-level `due_at` is the latest item `scheduled_at`, so the group does not become due until every item has reached its intended interval.

The backend owns activation timestamps. Clients may submit optional `response_time_ms`, but they cannot choose `anchor_at`, `scheduled_at`, review order, task status, or due time.

Stage 7 uses no background workers in this local MVP. Reconciliation is idempotent and runs from normal participant-facing reads. Stage 7 does not implement delayed-recall answer submission, observations, notifications, curve fitting, or experiment completion. Stage 8 will add the delayed-recall test interface.

## Stage 8 Delayed Recognition Scope

Stage 8 adds real delayed recognition after a task becomes due:

- start a due task through `POST /api/participants/{participant_id}/tasks/{task_id}/delayed-test/start`;
- read delayed-test progress through `GET /api/participants/{participant_id}/tasks/{task_id}/delayed-test/progress`;
- retrieve the next unanswered prompt through `GET /api/participants/{participant_id}/tasks/{task_id}/delayed-test/next`;
- submit one delayed recognition answer per task item through `POST /api/participants/{participant_id}/tasks/{task_id}/delayed-test/attempts`;
- read aggregate task results through `GET /api/participants/{participant_id}/tasks/{task_id}/delayed-test/results`.

Starting a delayed test requires an active participant-owned experiment, frozen assignment, exact assigned item count, every item mastered, every item anchored and scheduled, server time at or after task `due_at`, and no completed delayed-response set. Starting a test sets `testing_started_at` once. Repeated starts while `testing` return current state without resetting progress.

Delayed-test item order is deterministic from the experiment seed, task identity, a delayed-recall namespace, and sorted task-item IDs. Refreshing resumes the first unanswered item. Recognition alternatives are generated by the backend from the experiment seed, task, task item, phase, and attempt sequence, so refreshing before answering reproduces the same options.

During an active delayed test, participants see the source prompt, four target-language alternatives, and a separate "I don't remember" button. The frontend and API responses do not reveal correctness, canonical answers, normalized canonical answers, hints, or per-item result details. Submissions show only a neutral "Response recorded" state. Duplicate pending submissions are disabled.

The backend validates that submissions are one of the generated alternatives or `__DONT_REMEMBER__`, then calculates answer normalization, correctness, server `attempted_at`, `actual_retention_seconds`, `planned_interval_seconds`, and `lateness_seconds`. Actual retention uses each item's own `anchor_at`. Answer normalization remains conservative: NFC, trim, collapse internal whitespace, and casefold only.

The final task-item attempt completes the task. Completing every task completes the experiment. Delayed-test completion does not unlock additional tasks.

Aggregate results are available only after the full task is complete. They include accuracy, correct count out of total, planned interval, actual-retention summaries, lateness summary, and observation counts. Participant-facing results do not expose raw answers, task-item IDs, per-item correctness, or canonical answers.

Stage 8 does not implement notifications, email, background workers, external schedulers, curve fitting, or curve-model persistence.

## Stage 9 Personal Curve Scope

Stage 9 adds explicit personal forgetting-curve fitting:

- check completed-experiment eligibility through `GET /api/participants/{participant_id}/experiments/{experiment_id}/curve-eligibility`;
- fit through explicit `POST /api/participants/{participant_id}/experiments/{experiment_id}/curve-fit`;
- list participant curves through `GET /api/participants/{participant_id}/curves`;
- read the latest language-pair curve through `GET /api/participants/{participant_id}/curves/latest?language_pair_id=...`;
- read curve details through `GET /api/participants/{participant_id}/curves/{curve_id}`;
- view curve history at `/curves`;
- view curve detail at `/curves/[curveId]`.

The fitted function is:

```text
R(t) = exp[-(t/T)^c]
```

`b = 1` is fixed because initial retention is normalized by protocol. `T` is a positive time scale in seconds. `c` is a positive shape parameter.

Fitting uses valid item-level delayed-recall attempts, not aggregate percentages. Each observation uses `t = actual_retention_seconds` and `y = is_correct`. Planned intervals are used for eligibility and observed-point grouping, not as the likelihood time value. The fitting objective is Bernoulli negative log likelihood.

Official curves are scoped by `participant_id + language_pair_id`. Different participants and different directional language pairs never share a fitted curve.

Eligibility requires at least five completed task time points, at least five distinct planned intervals, completed tasks, complete delayed-attempt sets, at least one valid observation at each included time point, positive actual retention values, and at least one correct plus one incorrect valid observation. If these requirements are not met, the system returns an insufficient-data response and creates no model.

Curve versions are append-only. Each version stores the exact included delayed-recall attempts and aggregate observed points. A later eligible experiment can generate V2 without overwriting V1. A repeated fit request for the same trigger experiment returns the already-saved curve.

The optimizer uses deterministic finite-bounded transformed parameters (`log_T`, `log_c`). Failed, non-finite, or unconverged optimizer results create no curve rows and no fabricated fallback parameters.

Participant-facing curve responses may show aggregate observed-point counts and rates. They must not expose raw user answers, canonical target answers, individual item correctness, or internal vocabulary IDs.

## Stage 10A Research Read Scope

Stage 10A replaces the mock research participant and experiment drill-downs with real read-only backend data:

- list real participants through `GET /api/research/participants`;
- search by Internal ID, Display Name, and Participant Code;
- load participant details through `GET /api/research/participants/{participant_id}`;
- list participant curve versions through `GET /api/research/participants/{participant_id}/curves`;
- load experiment drill-downs through `GET /api/research/experiments/{experiment_id}`;
- show real experiment status, task completion, learning-attempt counts, delayed-recall counts, delayed accuracy, valid/excluded observation counts, planned versus actual retention summaries, and official curve parameters when available;
- show no-curve eligibility states without fitting a curve inside a research GET endpoint.

Research read endpoints must not create, edit, delete, repair, or fit participant experimental data. They expose aggregate research summaries only. They must not expose raw participant answers, canonical target answers, normalized canonical answers, vocabulary item IDs, or individual item correctness.

Research routes remain independent from participant browser sessions. They must not read, write, clear, or redirect based on `forgetting_curve_v2_participant_session`.

This remains a local-only MVP without researcher authentication. Authentication and authorization are required before public deployment.

## Final Local Export Scope

The final planned stage adds minimal researcher CSV exports and final local-run documentation. It does not add tables, migrations, researcher authentication, complex dashboards, uploads, raw-record editing, or data repair workflows.

Export endpoints:

- `GET /api/research/exports/delayed-recall.csv`
- `GET /api/research/exports/learning-attempts.csv`

Both exports are read-only, local-only, UTF-8 with BOM, and capped at 100,000 rows. Filters are applied by backend database query, not by frontend filtering. Supported filters are `participant_id`, `experiment_id`, and `language_pair_id` on both exports, plus `valid_only` for delayed recall. Unknown filter IDs return a valid empty CSV.

The delayed-recall export has one row per `delayed_recall_attempt`. It may include participant codes, display aliases, source text snapshots, user answers, normalized answers, correctness, actual retention seconds, planned interval seconds, lateness seconds, validity/exclusion fields, and curve-model membership count. It must not include `canonical_target_text_snapshot`.

The learning-attempt export has one row per `learning_attempt`. It may include source and canonical snapshots because learning mode already provides answer feedback. Current item counters in this export are current `experiment_task_items` snapshots, not reconstructed historical values.

Exports contain participant codes, aliases, answers, and experimental results. They must not be exposed publicly without researcher authentication and authorization. Participant Codes are not strong authentication secrets.

## Post-Completion Cleanup And Official Vocabulary Scope

The post-completion cleanup keeps the local MVP complete without adding a new stage:

- provide a single idempotent command, `uv run python -m app.scripts.prepare_official_experiment_data`;
- deactivate only the identifiable Stage 9 smoke-test language pair, while preserving its historical participant, experiment, task, attempt, vocabulary, and curve records;
- populate exactly 100 active vocabulary items for French, German, Japanese, Korean, Simplified Chinese, and Spanish to English;
- store the official CSV source files under `backend/data/vocabulary/`;
- keep active public language-pair APIs free of the inactive smoke pair;
- make `/experiments/new` show active vocabulary availability and exact shortage messages before draft creation;
- render participant-facing directional pair labels from nested source and target language display names.

The vocabulary lists are suitable starter data for local verification. A researcher should review and improve them before using the app for real study collection.

## Participant Experience

Participant records will include:

- `id`
- `participant_code`
- `display_name`
- `created_at`
- `updated_at`

`display_name` is an alias, not an authenticated username.

Missing participant session is a normal state. It must not show "Something went wrong" or "Retry". Participant routes without a session should redirect to home or resume.

Forgetting a session clears browser `localStorage` only and redirects to home.

Participant Codes use `P-XXXXXXXX` and are generated by the backend with a non-ambiguous uppercase alphabet. Codes are immutable and do not expose sequential database IDs. Resume input is trimmed and uppercased before lookup.

Participant Code alone is not strong authentication. Before public deployment, participant recovery needs stronger protection such as a recovery PIN or proper authentication.

## Home Page Without A Participant Session

The home page should show:

- Create New Participant
- Resume by Participant Code
- Research

The home page should not show:

- Resume Current Experiment
- Create Design

## Home Page With A Participant Session

The home page should show:

- participant display name
- Participant Code
- Open Dashboard
- New Experiment
- Switch Participant
- Research

## Research UX

Research pages must never modify participant `localStorage`.

Research routes must not read participant `localStorage`, write participant
`localStorage`, change the current participant session, or show participant-session
errors. Research navigation is isolated from participant prototype navigation.

The participant list will show:

- Internal ID
- Display Name
- Participant Code
- Language Pairs
- Experiments
- Task Progress
- Latest Status
- Latest Curve

Researcher authentication will be required before public deployment.

The research landing page at `/research` links to Participants, Languages, Language Pairs, and Vocabulary. The participant research drill-down at `/research/participants` is backed by real read-only APIs.

Research routes must not mount participant-session readers. A participant session may exist in the browser, but research pages do not read or write it.

## Experiment Drill-Down

Experiment detail pages show:

- experiment ID;
- participant display name and participant code;
- language pair;
- experiment status;
- created, activated, completed, and cancellation timestamps when available;
- task count and items per task;
- learning-attempt count;
- delayed-recall count;
- valid observation count;
- excluded observation count;
- delayed-recall accuracy when delayed responses exist;
- planned versus actual retention summaries;
- task completion table;
- official curve details or no-curve eligibility reasons.

The task completion table includes task order, planned retention interval,
status, assigned count, mastered count, anchored count, learning attempts,
delayed responses, correct delayed responses, accuracy when completed,
representative actual retention, mean lateness, and completed time.

## Curve Presentation

When an official curve exists, the experiment page presents:

- formula `R(t) = exp[-(t/T)^c]`;
- `b = 1`, fixed because initial retention is normalized in this protocol;
- `T` as seconds plus a human-readable duration;
- `c` as the curve-shape parameter;
- valid observations, completed time points, log likelihood, convergence status,
  and fitted timestamp;
- observed versus predicted time points;
- version history for multiple curves on the same participant plus language pair.

When fewer than five completed time points are available, the page shows insufficient-data messaging and does not display fake fitted parameters.

## Dynamic Language Concepts

Languages and language pairs are database concepts. New experiment language selection uses the public backend list at `GET /api/language-pairs?active=true` and must not silently fall back to hardcoded frontend pairs.

The new-experiment page requires a current participant session. It displays the current participant identity, loads active language pairs from the real API, shows active vocabulary counts for every available pair, validates interval rows as seconds, minutes, hours, or days, and creates persisted experiment drafts.

Adding a real language or language pair should be a database/data operation, not a backend enum or frontend dropdown source-code change.

Language-pair direction matters. A source language and target language are separate relationships, so English to Chinese and Chinese to English are separate records.

Inactive languages, language pairs, and vocabulary items remain stored for historical integrity. Active flags control availability for new workflows.

Participant-facing language-pair labels should be composed from nested `source_language.display_name` and `target_language.display_name` so historical stored pair labels cannot make the direction ambiguous.

`language_code` is immutable after creation. `source_language_id` and `target_language_id` are immutable after a language pair is created. Vocabulary text can be corrected, but moving a vocabulary item to a different language pair requires creating a replacement item and deactivating the old one.

## Vocabulary Import

Researchers can import vocabulary by selecting an active language pair, choosing a CSV or JSON file, and running a dry-run preview before insertion.

CSV requires:

```csv
source_text,canonical_target_text
苹果,apple
房子,house
```

JSON may be either an array of item objects or an object with an `items` array. Import preserves Unicode, trims surrounding whitespace, rejects empty normalized values, supports `duplicate_policy=skip` and `duplicate_policy=error`, and validates all rows before inserting. Non-dry-run imports use one transaction so a failed import does not leave partial rows. The current limits are 1 MB and 1,000 rows.

## Study Versus Delayed Test

Study mode can teach: it may show whether the answer was correct and reveal the canonical answer.

Delayed-test mode records delayed recognition attempts: it must not reveal correctness, canonical answers, or immediate scoring feedback during the test.

The real Stage 6 task route is a learning route, not a delayed-test route. It may reveal canonical answers during study and after mastery submissions. Stage 7 activation review also reveals canonical answers because it is presentation and confirmation, not a test. Stage 8 delayed-test neutrality applies to `/tasks/[taskId]/test` until the task is complete.
