# Design System

The visual direction is inspired by the clarity and study-focused interaction of Anki and apps.ankiweb.net, without copying Anki branding, logos, illustrations, exact page text, source code, or proprietary assets.

## Palette

- Background: warm off-white
- Typography: dark navy
- Accent: restrained teal
- Surface: near-white cards
- Borders: quiet cool gray
- Focus: high-visibility warm outline

Current Stage 2 tokens:

- `--color-background`: `#fbf7ef`
- `--color-surface`: `#fffdf8`
- `--color-text`: `#102033`
- `--color-muted`: `#526475`
- `--color-primary`: `#197d7a`
- `--color-primary-strong`: `#0f5f5d`
- `--color-focus`: `#f5a524`
- success, warning, and priority tones use light backgrounds plus text labels so status never depends on color alone.

## Typography

- Page titles use large, dark navy type with short line length.
- Section titles use compact hierarchy for forms, cards, and dashboards.
- Body copy uses relaxed line height and restrained width for reading comfort.
- Letter spacing remains `0`.

## Layout

- Use generous whitespace and readable content width.
- Favor simple bordered cards for focused status and task surfaces.
- Keep desktop and mobile layouts responsive.
- Avoid dense business logic screens until the data model is implemented.
- Keep one obvious primary action per screen. Secondary actions use quieter bordered buttons or text links.

## Components

- Use clear primary and secondary buttons.
- Keep button labels direct and action-oriented.
- Provide accessible focus indicators for interactive controls.
- Provide loading, success, and failure states for network-backed UI.
- Cards are simple 8px-radius surfaces with subtle borders.
- Task cards show task number, item count, retention interval, status text, timing, accuracy when relevant, and a state-appropriate action.
- Delayed-test-due cards are visually prioritized above ready-to-start cards.
- Research table rows use visible hover and focus states while keeping semantic links on display name, participant code, and experiment IDs.
- Research detail pages use definition-grid cards for dense metadata.
- Research management forms use API-backed loading, empty, success, and error states for languages, language pairs, vocabulary, and import preview.
- Language and language-pair management tables expose immutable fields as readable text, not editable controls.
- Vocabulary import shows row-level validation errors and preview rows before enabling the final import action.
- Participant creation displays the generated Participant Code prominently and keeps it visible with copy feedback.
- Participant dashboard pages show real browser-session identity, real persisted experiment counts, current draft or active experiments, and a no-experiment empty state rather than demo task data.
- Browser-session switching uses direct actions: resume another participant, create a new participant, forget this browser session, or cancel back to dashboard.
- Experiment creation uses interval rows with value plus unit controls. Add and remove actions keep task count bounded while normalized-second validation catches duplicate intervals.
- Experiment creation shows active vocabulary availability for the selected pair and the full active-pair list. Shortage messages state the exact required count, selected directional pair, and available active count.
- Participant experiment detail pages show status, task schedule, and assigned item counts only. They do not show vocabulary text or vocabulary item identifiers before task workflows exist.
- Draft experiment activation uses an explicit confirmation because it freezes vocabulary assignment.
- Real task learning pages use the same focused study-card surface as the prototype, but load frozen task snapshots from the participant-scoped API.
- A ready task shows an overview and a Start Task button; it does not auto-start on page load.
- The study pass shows one source prompt at a time, hides the canonical answer until Show Answer, and exposes Previous, Next, and Begin Mastery Check controls.
- The mastery check shows the source prompt, four target-language recognition alternatives, and a separate "I don't remember" button. After submission it shows correctness, the frozen canonical answer, and consecutive-correct progress out of three.
- Learning completion names Activation Review as the next step and links there, but does not anchor items automatically.
- Activation Review shows frozen source and canonical target text together because it is review, not a test.
- Activation Review uses an explicit Confirm and Start Interval action for each item. Rendering the page must not start an interval.
- Activation completion shows the group-level due time, Return to Dashboard, View Waiting Status, and Open Next Ready Task when one was unlocked.
- Waiting pages show backend schedule data, accessible remaining duration, activated time, due time, and state-appropriate delayed-test actions when the backend reports `due`, `testing`, or `completed`.
- Real delayed-test pages show a due overview first and do not auto-start on load.
- Active delayed-test pages show only the source prompt, four target-language recognition alternatives, a separate "I don't remember" button, response progress, and neutral response-recorded acknowledgement.
- Delayed-test completion pages show aggregate accuracy, correct count out of total, planned interval, actual-retention summary, and navigation back to dashboard or experiment.
- Completed experiment pages show curve eligibility. Eligible experiments show a Generate Personal Curve button only after eligibility loads; fitting is never automatic on page load.
- Ineligible curve panels explain completed versus required time points and backend reasons.
- Existing curves show a View Personal Curve action.
- Curve list pages group versions by language pair and show newest versions first.
- Curve detail pages show formula, fixed `b = 1`, `T`, `c`, observation count, time-point count, likelihood, convergence, fitted timestamp, observed points, and version history.
- Curve visualizations use responsive SVG with labeled axes, a fitted line, observed aggregate markers, predicted-at-point markers, and a legend that does not rely on color alone. The x-axis is labeled as log-scaled retention time so minutes-to-days intervals remain readable.
- Research participant pages use real API-backed loading, pagination, search, status filtering, empty, and backend error states. They do not fall back to mock records when the backend is unavailable.
- Research participant detail pages show real participant identity, experiment counts, task completion, learning and delayed-recall counts, valid observation counts, language pairs, official curve counts, real experiment rows, and curve-version groups by directional language pair.
- Research experiment detail pages show real task aggregate tables, learning versus delayed-recall counts, delayed accuracy only when available, planned versus actual retention summaries, official curve parameters when persisted, and no-curve eligibility reasons without fabricated parameters.
- Research curve views link within the research namespace so they do not depend on the current participant browser session.
- The research landing page includes a simple Research Data Export section with two direct download actions: delayed-recall CSV and learning-attempt CSV. It shows a prominent local-only privacy warning, loading state while preparing a file, success feedback with the downloaded filename, and accessible backend error feedback.
- Export controls are not shown in participant-mode pages and do not read or write participant browser-session storage.

## Study And Test Feedback

Study mode may show:

- participant answer;
- canonical answer;
- correct or incorrect result;
- consecutive correct progress.

Delayed-test mode must show only a neutral response-recorded state. It must not reveal correctness or the canonical answer.

Delayed-test completion may show aggregate accuracy only after every prompt in the task is answered. It must not show per-item answers, per-item correctness, task-item IDs, or canonical answers.

## Keyboard And Responsive Rules

- Enter submits unanswered study and delayed-test cards.
- Enter continues after feedback or neutral recorded state.
- Focus returns to the answer field for the next card.
- Duplicate mastery submissions are disabled while a submission is pending.
- Duplicate activation confirmations are disabled while a submission is pending.
- Tables scroll horizontally on narrow screens.
- Task cards stack on mobile.
- Study cards preserve comfortable input width.
- Motion is limited and respects `prefers-reduced-motion`.
- Research participant rows can be opened with Enter or Space.
- The no-session/public header shows only Home/product identity and Research. Participant-context routes may show Dashboard, New Experiment, Switch Participant, Research, and compact current participant identity.
- Participant-facing language-pair labels use nested source and target language names, such as `Japanese → English`, rather than trusting a stored pair display label.
- Research header mode shows research navigation and does not read participant localStorage.
