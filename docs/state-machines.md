# State Machines

## Browser Participant Session

```text
checking localStorage
-> no session
-> participant session
-> forgotten browser session
-> no session
```

Invalid localStorage JSON, unsupported session versions, or missing required
fields are cleared and treated as `no session`.

Creating or resuming a participant writes the browser session. Forgetting a
browser session clears only localStorage and does not delete the participant
database record.

## Participant Route Gate

```text
checking localStorage
-> valid session -> render participant route
-> no session -> redirect home
```

`/dashboard`, `/experiments/new`, and `/experiments/[experimentId]` use this
gate. Research routes do not read or write participant browser session state.

## Task State

```text
locked
-> ready
-> learning
-> activation_review
-> waiting
-> due
-> testing
-> completed
```

Only one task may be in `learning` or `activation_review` at a time.

Multiple tasks may be `waiting`.

Due or testing delayed tests take priority over starting another ready task.

Stage 5A stores the full status vocabulary but only creates and uses `locked`
and `ready`. Draft tasks start `locked`; activation sets every task in the
experiment to `ready` so participants can choose which task to start first.

Stage 6 implements:

```text
ready -> learning -> activation_review
```

`ready -> learning` occurs only when the participant explicitly starts the task.
Opening `/tasks/[taskId]/study` does not auto-start it.

`learning -> activation_review` occurs only after every assigned task item is
mastered in the mastery check. Completion of the study pass alone does not
change the task to `activation_review`.

Stage 6 does not implement:

- changing other task availability after learning alone;
- setting `due_at` or creating a retention anchor during mastery.

Stage 7 implements:

```text
activation_review -> waiting -> due
```

`activation_review -> waiting` occurs only after the participant explicitly
confirms every assigned item during activation review. Each confirmation records
that item's server-side `anchor_at` and `scheduled_at`.

`waiting -> due` occurs by backend reconciliation when server time reaches task
`due_at`. Task `due_at` is the latest item `scheduled_at`, so the task is not due
until every anchored item has reached its interval.

Final activation review does not unlock another task. Tasks are already made
`ready` during experiment activation unless they have progressed to a later
state.

Stage 8 implements:

```text
due -> testing -> completed
```

`due -> testing` occurs only when the participant explicitly starts the delayed test. Opening `/tasks/[taskId]/test` does not auto-start it.

`testing -> completed` occurs only after every assigned task item has exactly one delayed-recall attempt. The final attempt sets `completed_at` once and does not alter item anchors or schedules.

Starting a ready learning task is blocked while another task in the same experiment is `due` or `testing`.

## Learning Item Mastery

```text
unmastered
-> correct once
-> mastered after second consecutive correct
```

An incorrect answer keeps the item unmastered and resets consecutive-correct
progress to zero. Mastered items are not served again by the next-item endpoint.
The task moves to `activation_review` only when no unmastered items remain.

## Experiment State

```text
draft
-> active
-> completed
-> cancelled
```

Stage 5A implements:

```text
draft -> active
draft -> cancelled
active -> cancelled
```

Stage 8 completes an active experiment when every task is completed. Stage 9 can generate curve parameters from a completed experiment only through an explicit fit request.

## Delayed Recall

```text
not started
-> due state visible
-> testing started
-> item response recorded
-> next unanswered item
-> completed
-> aggregate results visible
```

Delayed recall preserves item-level `anchor_at` and records `actual_retention_seconds` for each item.

During `testing`, the participant sees only the source prompt, answer input, progress, and neutral response-recorded state.

During `testing`, delayed tests must not reveal immediate correctness feedback, canonical answers, normalized canonical answers, or per-item result details.

Every delayed item is submitted once. Refreshing the page resumes the first unanswered item in the deterministic delayed-recall order.

After `completed`, the participant may view aggregate task results: accuracy, correct count, planned interval, actual-retention summary, lateness summary, and observation counts. Per-item answers and correctness remain hidden from participant-facing results.

## Personal Curve Fitting

```text
completed experiment
-> eligibility check
-> insufficient data
```

or:

```text
completed experiment
-> eligibility check
-> eligible
-> explicit Generate Personal Curve
-> optimizer converged
-> curve version saved
-> curve detail visible
```

or:

```text
completed experiment
-> eligibility check
-> eligible
-> explicit Generate Personal Curve
-> optimizer failed or non-finite
-> no curve rows saved
```

Eligibility checks are read-only. They never create a curve.

The fit trigger is explicit and participant-scoped:

```text
POST /api/participants/{participant_id}/experiments/{experiment_id}/curve-fit
```

Curve versions are append-only per participant plus directional language pair:

```text
no curve
-> Personal Curve V1
-> Personal Curve V2
-> Personal Curve V3
```

Historical versions are not overwritten. Each version freezes the exact delayed-recall attempts used for fitting.

The fitted model is `R(t) = exp[-(t/T)^c]`, with `b = 1` fixed. The optimizer uses actual retention seconds for likelihood. Planned intervals are used only for eligibility and observed-point grouping.
