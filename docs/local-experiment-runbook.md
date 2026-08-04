# Local Experiment Runbook

This is a local research MVP. Do not expose it publicly. Researcher pages and CSV exports are unauthenticated and can reveal participant codes, aliases, answers, and experimental results. Participant Codes are not strong authentication secrets.

The SQLite database is stored at:

```text
backend/forgetting_curve_v2.sqlite3
```

## 1. Install Backend Dependencies

```bash
cd /Users/huhao/Desktop/CODE_Project/ForgettingCurveV2/backend
uv sync
```

## 2. Install Frontend Dependencies

```bash
cd /Users/huhao/Desktop/CODE_Project/ForgettingCurveV2/frontend
npm install
```

## 3. Run Alembic Migrations

```bash
cd /Users/huhao/Desktop/CODE_Project/ForgettingCurveV2/backend
uv run alembic upgrade head
```

The current head is `20260803_0008`.

## 4. Run Multilingual Seed

```bash
cd /Users/huhao/Desktop/CODE_Project/ForgettingCurveV2/backend
uv run python -m app.scripts.seed_multilingual_foundation
```

## 5. Prepare Official Experiment Data

Run the combined cleanup and vocabulary population command:

```bash
cd /Users/huhao/Desktop/CODE_Project/ForgettingCurveV2/backend
uv run python -m app.scripts.prepare_official_experiment_data
```

The command is idempotent. It deactivates only the identifiable Stage 9 smoke language pair, preserves historical records, and ensures French, German, Japanese, Korean, Simplified Chinese, and Spanish to English each have exactly 100 active vocabulary items. The source CSVs live in:

```text
backend/data/vocabulary/
```

Review the CSVs before real data collection.

## 6. Start Backend

Default port:

```bash
cd /Users/huhao/Desktop/CODE_Project/ForgettingCurveV2/backend
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Alternate port example:

```bash
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```

## 7. Start Frontend

Default backend URL comes from `frontend/.env.example`:

```text
NEXT_PUBLIC_BACKEND_API_URL=http://127.0.0.1:8000
```

Default frontend port:

```bash
cd /Users/huhao/Desktop/CODE_Project/ForgettingCurveV2/frontend
npm run dev
```

Alternate ports example:

```bash
cd /Users/huhao/Desktop/CODE_Project/ForgettingCurveV2/frontend
NEXT_PUBLIC_BACKEND_API_URL=http://127.0.0.1:8010 npm run dev -- --port 3001
```

## 8. Add Or Import Vocabulary

Open:

```text
http://127.0.0.1:3000/research/vocabulary
http://127.0.0.1:3000/research/vocabulary/import
```

Create vocabulary manually or import UTF-8 CSV/JSON for the selected directional language pair. Official local starter CSVs are already available under `backend/data/vocabulary/` after source checkout, but researcher review is still required before a real study.

## 9. Create Or Resume Participant

Open:

```text
http://127.0.0.1:3000/participant/create
http://127.0.0.1:3000/participant/resume
```

The browser stores the current participant under `forgetting_curve_v2_participant_session`.

## 10. Create Experiment

Open:

```text
http://127.0.0.1:3000/experiments/new
```

Choose a real active language pair with enough active vocabulary. The page shows required vocabulary, available vocabulary, and exact shortage messages before draft creation. Activate the draft from the experiment detail page when ready.

## 11. Complete Learning

Use the dashboard or experiment detail page to open ready tasks:

```text
http://127.0.0.1:3000/tasks/{taskId}/study
```

Study each source prompt, begin mastery, and answer until every item has two consecutive correct answers.

## 12. Complete Activation Review

Open:

```text
http://127.0.0.1:3000/tasks/{taskId}/activation
```

Confirm each item to start its item-level retention interval. The system records `anchor_at` and `scheduled_at` on the backend.

## 13. Wait For Delayed Test

Open:

```text
http://127.0.0.1:3000/tasks/{taskId}/waiting
```

The backend reconciles `waiting -> due` during participant-facing reads when server time reaches the task due time.

## 14. Complete Delayed Recall

Open:

```text
http://127.0.0.1:3000/tasks/{taskId}/test
```

Delayed recall shows no answer feedback during the test. Aggregate results are available after every assigned item receives one delayed answer.

## 15. Generate Personal Curve

After an experiment has five completed time points and eligible valid observations, open the completed experiment detail page and choose Generate Personal Curve. Fitting is explicit and never automatic on page load.

## 16. View Research Pages

Open:

```text
http://127.0.0.1:3000/research
http://127.0.0.1:3000/research/participants
http://127.0.0.1:3000/research/participants/{participantId}
http://127.0.0.1:3000/research/experiments/{experimentId}
```

Research pages are read-only views over real data and do not depend on the participant browser session.

## 17. Export CSV Files

Use the Research Data Export section on:

```text
http://127.0.0.1:3000/research
```

Or download directly:

```bash
curl -OJ http://127.0.0.1:8000/api/research/exports/delayed-recall.csv
curl -OJ http://127.0.0.1:8000/api/research/exports/learning-attempts.csv
```

Optional filters:

```bash
curl -OJ 'http://127.0.0.1:8000/api/research/exports/delayed-recall.csv?participant_id=1&valid_only=true'
curl -OJ 'http://127.0.0.1:8000/api/research/exports/learning-attempts.csv?experiment_id=1'
```

Exports use UTF-8 with BOM and are capped at 100,000 rows.

## 18. Back Up The SQLite Database

Stop writes when possible, then run:

```bash
cd /Users/huhao/Desktop/CODE_Project/ForgettingCurveV2
mkdir -p backend/backups
sqlite3 backend/forgetting_curve_v2.sqlite3 ".backup 'backend/backups/forgetting_curve_v2_backup.sqlite3'"
```

Timestamped backup example:

```bash
sqlite3 backend/forgetting_curve_v2.sqlite3 ".backup 'backend/backups/forgetting_curve_v2_$(date +%Y%m%dT%H%M%S).sqlite3'"
```

## 19. Stop Servers

Press `Ctrl+C` in the backend and frontend terminal sessions.
