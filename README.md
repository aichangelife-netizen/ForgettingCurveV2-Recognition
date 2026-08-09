# ForgettingCurve V2

ForgettingCurve V2 is a clean, local-only foundation for a multilingual personal forgetting-curve research system.

This project is separate from the original `ForgettingCurve` V1 project. V1 source, participant records, experimental records, and the V1 SQLite database are not copied into V2.

## Current Stage

The project currently includes:

- a minimal FastAPI backend;
- a `GET /health` endpoint;
- SQLite and SQLAlchemy configuration;
- Alembic migration scaffolding;
- dynamic database records for languages, directional language pairs, and vocabulary ownership;
- read-only language and language-pair APIs;
- researcher-facing language, language-pair, vocabulary, and vocabulary-import APIs;
- official local vocabulary CSVs for six source-to-English language pairs;
- API-backed research pages for managing multilingual data;
- API-backed language-pair selection on the new-experiment prototype;
- real participant creation and participant-code resume APIs;
- browser-only current participant session storage;
- session-aware home, dashboard, participant switching, and new-experiment prototype routes;
- real participant-owned experiments with grouped tasks and frozen vocabulary assignment;
- group-scoped learning materials, study pass, and two-consecutive-correct recognition mastery checks;
- activation review with explicit item-level retention anchors, waiting schedules, due reconciliation, and next-task unlocking;
- real delayed recognition with one no-feedback response per anchored task item, item-level actual retention seconds, aggregate task results, and experiment completion;
- explicit exponential-power personal curve fitting with append-only curve versions, exact attempt membership, and observed versus predicted aggregate points;
- real read-only research participant registry, participant drill-downs, experiment drill-downs, task aggregates, retention summaries, and curve/no-curve states;
- local-only research CSV exports for delayed-recall observations and learning attempts;
- idempotent multilingual seed and official experiment-data preparation commands;
- a minimal Next.js App Router frontend;
- Stage 2 and Stage 2.1 demo workflows preserved only under explicit demo routes;
- frontend and backend automated tests;
- product, data model, state machine, design, and implementation planning docs.

The project does not implement notifications, background workers, external schedulers, hosted services, or researcher authentication.

## Local-Only Status

This repository currently runs locally only. It has no Git or GitHub setup, and Git has not been initialized for this V2 directory.

## Project Layout

```text
ForgettingCurveV2/
├── backend/
├── frontend/
├── docs/
├── README.md
└── .gitignore
```

## Backend

The backend uses Python 3.12, FastAPI, SQLAlchemy 2.x, Alembic, SQLite, and uv.

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.scripts.seed_multilingual_foundation
uv run python -m app.scripts.prepare_official_experiment_data
uv run pytest
uv run uvicorn app.main:app --reload
```

Health check:

```bash
curl http://127.0.0.1:8000/health
```

Expected response:

```json
{
  "status": "ok",
  "service": "forgetting-curve-v2"
}
```

The V2 database path is `backend/forgetting_curve_v2.sqlite3`, resolved relative to the backend project directory.

Stage 3A read APIs:

```bash
curl http://127.0.0.1:8000/api/languages
curl 'http://127.0.0.1:8000/api/languages?active=true'
curl http://127.0.0.1:8000/api/language-pairs
curl 'http://127.0.0.1:8000/api/language-pairs?active=true'
```

Seeded languages and language pairs are examples only, not the complete supported set.

The official local experiment-data preparation command deactivates only the Stage 9 smoke-test language pair when it can identify that exact historical pair, preserves its participants, experiments, vocabulary, attempts, and curves, and populates these active language pairs to exactly 100 active vocabulary items each:

- French → English
- German → English
- Japanese → English
- Korean → English
- Simplified Chinese → English
- Spanish → English

The source CSVs are stored in `backend/data/vocabulary/`. Review and improve vocabulary quality there before running a real study. The command is idempotent and safe to rerun:

```bash
cd backend
uv run python -m app.scripts.prepare_official_experiment_data
```

Stage 3B researcher write APIs:

```bash
curl http://127.0.0.1:8000/api/research/languages
curl http://127.0.0.1:8000/api/research/language-pairs
curl 'http://127.0.0.1:8000/api/research/vocabulary?language_pair_id=1'
```

The vocabulary import endpoint is `POST /api/research/vocabulary/import` with `multipart/form-data`. It accepts UTF-8 CSV, UTF-8 CSV with BOM, or JSON. CSV files require `source_text` and `canonical_target_text` headers, with optional `is_active`. JSON may be an array of items or an object with an `items` array. Imports default to dry-run preview, use `duplicate_policy=skip` or `duplicate_policy=error`, validate before inserting, and execute non-dry-run imports in one transaction. The local limits are 1 MB per file and 1,000 rows per import.

Researcher routes currently have no authentication because this is a local-only MVP. Authentication and authorization are required before any public deployment.

Stage 4 participant APIs:

```bash
curl -X POST http://127.0.0.1:8000/api/participants \
  -H 'Content-Type: application/json' \
  -d '{"display_name":"Hao"}'
curl -X POST http://127.0.0.1:8000/api/participant-sessions/resume \
  -H 'Content-Type: application/json' \
  -d '{"participant_code":"p-abcd2345"}'
curl http://127.0.0.1:8000/api/participants/1
```

Participant Codes use `P-XXXXXXXX` with a non-ambiguous uppercase alphabet. The browser stores only the current participant ID, code, and display name under `forgetting_curve_v2_participant_session`; there is no server-side browser-session table. Clearing the browser session does not delete participant data.

Participant Code alone is not strong authentication. A public deployment needs stronger recovery and authentication, such as a recovery PIN or account-based authentication.

Stage 5A experiment APIs:

```bash
curl -X POST http://127.0.0.1:8000/api/participants/1/experiments \
  -H 'Content-Type: application/json' \
  -d '{"language_pair_id":1,"task_count":5,"items_per_task":20,"random_seed":12345,"intervals":[{"interval_seconds":600},{"interval_seconds":3600},{"interval_seconds":86400},{"interval_seconds":259200},{"interval_seconds":604800}]}'
curl http://127.0.0.1:8000/api/participants/1/experiments
curl -X POST http://127.0.0.1:8000/api/experiments/1/activate
```

Stage 6 participant learning APIs:

```bash
curl -X POST http://127.0.0.1:8000/api/participants/1/tasks/1/start
curl http://127.0.0.1:8000/api/participants/1/tasks/1/learning/materials
curl -X POST http://127.0.0.1:8000/api/participants/1/tasks/1/learning/begin-check
curl http://127.0.0.1:8000/api/participants/1/tasks/1/learning/next
curl -X POST http://127.0.0.1:8000/api/participants/1/tasks/1/learning/attempts \
  -H 'Content-Type: application/json' \
  -d '{"task_item_id":1,"user_answer":"apple","response_time_ms":1200}'
```

Learning uses frozen task-item text snapshots. Study still shows the full source-target pair. Mastery is a four-alternative recognition task with an "I don't remember" option. The four alternatives contain the canonical target answer plus three unique distractors sampled from other target answers in the same task; a task needs at least four unique target answers to support recognition testing. A task moves from `ready` to `learning` only after the participant starts it, and moves to `activation_review` only after every assigned item is mastered with two consecutive correct recognition answers. Mastery completion makes activation review available; it is not the retention anchor.

Stage 7 activation APIs:

```bash
curl http://127.0.0.1:8000/api/participants/1/tasks/1/activation-review
curl -X POST http://127.0.0.1:8000/api/participants/1/tasks/1/activation-review/confirm \
  -H 'Content-Type: application/json' \
  -d '{"task_item_id":1,"response_time_ms":900}'
curl http://127.0.0.1:8000/api/participants/1/tasks/1/schedule
```

Activation review shows each frozen source and canonical target once more. Confirming an item records server-side `anchor_at`, sets `scheduled_at = anchor_at + task.interval_seconds`, and starts that item's retention interval. When every item is anchored, the task becomes `waiting`, task `due_at` is set to the latest item `scheduled_at`, and exactly one next locked task is unlocked to `ready` when present. Backend reads reconcile `waiting -> due` when server time reaches `due_at`. Stage 7 does not collect delayed-test answers or create curve observations.

Stage 8 delayed-recognition APIs:

```bash
curl -X POST http://127.0.0.1:8000/api/participants/1/tasks/1/delayed-test/start
curl http://127.0.0.1:8000/api/participants/1/tasks/1/delayed-test/progress
curl http://127.0.0.1:8000/api/participants/1/tasks/1/delayed-test/next
curl -X POST http://127.0.0.1:8000/api/participants/1/tasks/1/delayed-test/attempts \
  -H 'Content-Type: application/json' \
  -d '{"task_item_id":1,"user_answer":"apple","response_time_ms":1800}'
curl http://127.0.0.1:8000/api/participants/1/tasks/1/delayed-test/results
```

Delayed recognition tests start only when the backend says the task is due. Each prompt uses the same four-alternative recognition task with an "I don't remember" option, with distractors sampled from other target answers in the same task. During an active delayed test, API responses and the real frontend route do not reveal correctness, canonical answers, normalized canonical answers, or per-item results. The backend records one delayed-recall attempt per task item, stores ordinary selected target text or `__DONT_REMEMBER__` in `user_answer`, scores correct alternatives as 1 and wrong alternatives or "I don't remember" as 0, calculates actual retention seconds from each item's `anchor_at`, and exposes aggregate task results only after the whole task is complete. Completing the final task completes the experiment. Stage 8 does not fit or persist forgetting-curve models.

Stage 9 curve APIs:

```bash
curl http://127.0.0.1:8000/api/participants/1/experiments/1/curve-eligibility
curl -X POST http://127.0.0.1:8000/api/participants/1/experiments/1/curve-fit
curl http://127.0.0.1:8000/api/participants/1/curves
curl 'http://127.0.0.1:8000/api/participants/1/curves/latest?language_pair_id=1'
curl http://127.0.0.1:8000/api/participants/1/curves/1
```

Personal curves are scoped by `participant_id + language_pair_id`; directional pairs are never combined. The fitted function is `R(t) = exp[-(t/T)^c]` with `b = 1` fixed. Stage 9 uses valid item-level delayed-recognition attempts, actual retention seconds, and Bernoulli maximum likelihood. Fitting is explicit, never automatic on GET, and requires at least five completed time points, five distinct planned intervals, mixed correct/incorrect valid observations, positive actual retention times, and complete delayed-attempt sets. No 25% guessing floor is applied; the fitted quantity is correct-recognition probability under this experimental procedure. Curve versions are append-only and persist their exact included attempt membership plus aggregate observed points.

Stage 10A research read APIs:

```bash
curl 'http://127.0.0.1:8000/api/research/participants?search=P-ABCD2345&page=1&page_size=25'
curl http://127.0.0.1:8000/api/research/participants/1
curl http://127.0.0.1:8000/api/research/participants/1/curves
curl http://127.0.0.1:8000/api/research/experiments/1
```

These endpoints are read-only researcher views over real participants, experiments, task aggregates, learning versus delayed-recall counts, planned versus actual retention summaries, official curves, and no-curve eligibility reasons. They do not fit curves, create or repair participant data, expose raw answers, expose canonical target answers, expose vocabulary item IDs, or read/write browser participant session state. Researcher authentication is still required before public deployment.

Final local research export APIs:

```bash
curl -OJ http://127.0.0.1:8000/api/research/exports/delayed-recall.csv
curl -OJ http://127.0.0.1:8000/api/research/exports/learning-attempts.csv
curl -OJ 'http://127.0.0.1:8000/api/research/exports/delayed-recall.csv?participant_id=1&valid_only=true'
```

CSV exports are local-only, read-only, UTF-8 with BOM, and capped at 100,000 rows. The delayed-recall export includes participant and experiment metadata, source text snapshots, user answers, normalized answers, correctness, planned and actual retention seconds, lateness, fitting validity, exclusion reason, and curve-model membership count. It does not export canonical target snapshots. The learning-attempt export includes source and canonical snapshots, user answers, normalized answers, correctness, attempted time, response time, and current item mastery counters. Current item counters are current snapshots, not reconstructed historical values.

These exports contain participant codes, aliases, answers, and experimental results. Do not expose these endpoints publicly. Researcher authentication and authorization are required before any public deployment, and Participant Codes are not strong authentication secrets.

## Frontend

The frontend uses Next.js App Router and TypeScript.

```bash
cd frontend
npm install
npm run test
npm run lint
npm run build
npm run dev
```

Create a local `.env.local` from `frontend/.env.example` when needed.

Participant pages are available at `/participant/create`, `/participant/resume`, `/participant/switch`, and `/dashboard`. The Stage 2 mock dashboard is preserved at `/demo/dashboard`.

Participant experiment pages are available at `/experiments/[experimentId]`. Real task learning is available at `/tasks/[taskId]/study`, activation review at `/tasks/[taskId]/activation`, waiting status at `/tasks/[taskId]/waiting`, and real delayed recognition at `/tasks/[taskId]/test` for the current participant session. Participant-facing language-pair labels render from the nested source and target language names, such as `Japanese → English`, instead of relying on stored pair display names. Personal curve pages are available at `/curves` and `/curves/[curveId]`. Demo task routes remain available at `/tasks/demo/study`, `/tasks/demo/waiting`, and `/tasks/demo/test`.

Research pages are available at `/research`, `/research/participants`, `/research/participants/[participantId]`, `/research/experiments/[experimentId]`, `/research/languages`, `/research/language-pairs`, `/research/vocabulary`, and `/research/vocabulary/import`. Research participant and experiment drill-downs use real read-only backend data and remain isolated from participant browser session storage.

The `/research` landing page also provides direct local downloads for delayed-recall and learning-attempt CSV exports. Export links are not shown in participant-mode pages.

## Documentation

- [Product Spec](docs/product-spec.md)
- [Data Model](docs/data-model.md)
- [State Machines](docs/state-machines.md)
- [Design System](docs/design-system.md)
- [Implementation Plan](docs/implementation-plan.md)
- [Local Experiment Runbook](docs/local-experiment-runbook.md)
