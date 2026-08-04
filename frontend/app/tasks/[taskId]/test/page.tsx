"use client";

import { useParams, useRouter } from "next/navigation";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { PrimaryButton, PrimaryLinkButton, SecondaryLinkButton } from "@/components/ui/Buttons";
import { TextInput } from "@/components/ui/Inputs";
import { PageContainer } from "@/components/ui/PageContainer";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { EmptyState, ErrorState, InlineNotice, LoadingState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import {
  DelayedRecallApiError,
  getDelayedTestProgress,
  getDelayedTestResults,
  getNextDelayedTestItem,
  startDelayedTest,
  submitDelayedRecallAttempt,
  type DelayedRecallAttempt,
  type DelayedTestNextItem,
  type DelayedTestResults,
  type DelayedTestState,
} from "@/lib/api/delayed-recall";
import { listParticipantExperiments, type Experiment, type ExperimentTask } from "@/lib/api/experiments";
import { languagePairDirectionLabel } from "@/lib/api/languages";
import { useParticipantSession } from "@/lib/session/use-participant-session";

type LoadState = "loading" | "success" | "error" | "mismatch";
type Mode = "due" | "testing" | "recorded" | "complete";

export default function RealDelayedTestPage() {
  const router = useRouter();
  const params = useParams<{ taskId: string }>();
  const taskId = Number(params.taskId);
  const sessionState = useParticipantSession();
  const session = sessionState.session;
  const [loadState, setLoadState] = useState<LoadState>("loading");
  const [mode, setMode] = useState<Mode>("due");
  const [experiment, setExperiment] = useState<Experiment | null>(null);
  const [task, setTask] = useState<ExperimentTask | null>(null);
  const [testState, setTestState] = useState<DelayedTestState | null>(null);
  const [nextItem, setNextItem] = useState<DelayedTestNextItem | null>(null);
  const [results, setResults] = useState<DelayedTestResults | null>(null);
  const [lastAttempt, setLastAttempt] = useState<DelayedRecallAttempt | null>(null);
  const [answer, setAnswer] = useState("");
  const [promptShownAt, setPromptShownAt] = useState<number | null>(null);
  const [actionState, setActionState] = useState<
    "idle" | "starting" | "loading-next" | "submitting" | "loading-results"
  >("idle");
  const [errorMessage, setErrorMessage] = useState("");
  const answerRef = useRef<HTMLInputElement | null>(null);

  const loadResults = useCallback(
    async (participantId: number, currentTaskId: number) => {
      setActionState("loading-results");
      const loadedResults = await getDelayedTestResults(participantId, currentTaskId);
      setResults(loadedResults);
      setMode("complete");
      setActionState("idle");
    },
    [],
  );

  const loadNext = useCallback(
    async (participantId: number, currentTaskId: number) => {
      setActionState("loading-next");
      const loadedNext = await getNextDelayedTestItem(participantId, currentTaskId);
      setNextItem(loadedNext);
      setAnswer("");
      setLastAttempt(null);
      setMode("testing");
      setActionState("idle");
    },
    [],
  );

  useEffect(() => {
    if (sessionState.status !== "ready") {
      return;
    }
    if (!sessionState.session) {
      router.replace("/");
      return;
    }
    if (!Number.isInteger(taskId) || taskId <= 0) {
      setLoadState("error");
      return;
    }

    let ignore = false;
    async function loadInitialState() {
      try {
        const participantId = sessionState.session!.participantId;
        const experiments = await listParticipantExperiments(participantId);
        if (ignore) {
          return;
        }
        const located = findTask(experiments, taskId);
        if (!located) {
          setLoadState("mismatch");
          return;
        }
        setExperiment(located.experiment);
        setTask(located.task);
        const progress = await getDelayedTestProgress(participantId, taskId);
        if (ignore) {
          return;
        }
        setTestState(progress);
        setLoadState("success");
        if (progress.status === "completed") {
          await loadResults(participantId, taskId);
        } else if (progress.status === "testing") {
          await loadNext(participantId, taskId);
        } else {
          setMode("due");
        }
      } catch {
        if (!ignore) {
          setLoadState("error");
        }
      }
    }

    void loadInitialState();

    return () => {
      ignore = true;
    };
  }, [loadNext, loadResults, router, sessionState, taskId]);

  useEffect(() => {
    if (mode === "testing" && nextItem?.task_item_id && actionState === "idle") {
      answerRef.current?.focus();
      setPromptShownAt(performance.now());
    }
  }, [actionState, mode, nextItem?.task_item_id]);

  useEffect(() => {
    if (mode !== "recorded" || actionState !== "idle") {
      return;
    }
    function advanceOnEnter(event: KeyboardEvent) {
      if (event.key === "Enter") {
        event.preventDefault();
        void continueAfterRecorded();
      }
    }
    window.addEventListener("keydown", advanceOnEnter);
    return () => window.removeEventListener("keydown", advanceOnEnter);
  });

  async function startTest() {
    if (!session || !task || actionState !== "idle") {
      return;
    }
    setActionState("starting");
    setErrorMessage("");
    try {
      const started = await startDelayedTest(session.participantId, task.id);
      setTestState(started);
      setTask((current) =>
        current ? { ...current, status: "testing", testing_started_at: started.testing_started_at } : current,
      );
      await loadNext(session.participantId, task.id);
    } catch (error) {
      setErrorMessage(apiMessage(error, "Delayed test could not be started."));
      setActionState("idle");
    }
  }

  async function submitAnswer() {
    if (
      !session ||
      !task ||
      !nextItem ||
      actionState !== "idle" ||
      !answer.trim()
    ) {
      return;
    }
    setActionState("submitting");
    setErrorMessage("");
    try {
      const elapsedMs = promptShownAt
        ? Math.max(0, Math.round(performance.now() - promptShownAt))
        : undefined;
      const recorded = await submitDelayedRecallAttempt(session.participantId, task.id, {
        task_item_id: nextItem.task_item_id,
        user_answer: answer,
        response_time_ms: elapsedMs,
      });
      setLastAttempt(recorded);
      setTestState((current) =>
        current
          ? {
              ...current,
              status: recorded.task_status,
              answered_item_count: recorded.answered_item_count,
              remaining_item_count: recorded.remaining_item_count,
              completed_at: recorded.task_completed_at,
            }
          : current,
      );
      setTask((current) =>
        current
          ? {
              ...current,
              status: recorded.task_status as ExperimentTask["status"],
              completed_at: recorded.task_completed_at,
            }
          : current,
      );
      setMode("recorded");
    } catch (error) {
      setErrorMessage(apiMessage(error, "Response could not be recorded."));
    } finally {
      setActionState("idle");
    }
  }

  async function continueAfterRecorded() {
    if (!session || !task || !lastAttempt || actionState !== "idle") {
      return;
    }
    setErrorMessage("");
    if (lastAttempt.task_status === "completed") {
      try {
        await loadResults(session.participantId, task.id);
      } catch (error) {
        setErrorMessage(apiMessage(error, "Delayed-test results could not be loaded."));
        setActionState("idle");
      }
      return;
    }
    try {
      await loadNext(session.participantId, task.id);
    } catch (error) {
      setErrorMessage(apiMessage(error, "Next delayed-test prompt could not be loaded."));
      setActionState("idle");
    }
  }

  if (sessionState.status === "checking") {
    return (
      <PageContainer>
        <LoadingState label="Checking participant session..." />
      </PageContainer>
    );
  }

  if (!session) {
    return (
      <PageContainer>
        <LoadingState label="Redirecting to participant start..." />
      </PageContainer>
    );
  }

  if (loadState === "loading") {
    return (
      <PageContainer>
        <LoadingState label="Loading delayed test..." />
      </PageContainer>
    );
  }

  if (loadState === "mismatch") {
    return (
      <PageContainer>
        <EmptyState
          title="Task unavailable"
          description="This browser session cannot open that delayed test."
        />
      </PageContainer>
    );
  }

  if (loadState === "error" || !experiment || !task || !testState) {
    return (
      <PageContainer>
        <ErrorState message="Delayed test could not be loaded." />
      </PageContainer>
    );
  }

  return (
    <PageContainer size="narrow">
      <SectionHeader
        eyebrow="Delayed recall"
        title={languagePairDirectionLabel(experiment.language_pair)}
        description={`Task ${task.task_order}, ${formatInterval(task.interval_seconds)} planned retention interval.`}
      />

      {errorMessage ? (
        <InlineNotice title="Delayed-test update failed" tone="warning">
          {errorMessage}
        </InlineNotice>
      ) : null}

      {mode === "due" ? (
        <SurfaceCard className="study-card">
          <div className="study-meta">
            <StatusBadge tone="priority">Delayed Test Due</StatusBadge>
            <span>{testState.total_item_count} prompts</span>
          </div>
          <h2>Ready for Task {task.task_order}</h2>
          <dl className="detail-list">
            <div>
              <dt>Language pair</dt>
              <dd>{languagePairDirectionLabel(experiment.language_pair)}</dd>
            </div>
            <div>
              <dt>Planned interval</dt>
              <dd>{formatInterval(task.interval_seconds)}</dd>
            </div>
            <div>
              <dt>Due time</dt>
              <dd>{formatDateTime(task.due_at)}</dd>
            </div>
            <div>
              <dt>Items</dt>
              <dd>{testState.total_item_count}</dd>
            </div>
          </dl>
          <p className="lede">
            Responses are recorded without feedback while the delayed test is active.
            Aggregate results appear after every prompt is answered.
          </p>
          <div className="form-actions">
            <PrimaryButton
              disabled={actionState !== "idle"}
              onClick={startTest}
            >
              {actionState === "starting" ? "Starting..." : "Start Delayed Test"}
            </PrimaryButton>
            <SecondaryLinkButton href={`/experiments/${experiment.id}`}>
              Return to Experiment
            </SecondaryLinkButton>
          </div>
        </SurfaceCard>
      ) : null}

      {mode === "testing" && nextItem ? (
        <SurfaceCard className="study-card">
          <div className="study-meta">
            <StatusBadge tone="priority">Delayed Test</StatusBadge>
            <span>
              Prompt {nextItem.prompt_sequence_number} of {nextItem.total_item_count}
            </span>
          </div>
          <ProgressBar
            label="Responses recorded"
            max={nextItem.total_item_count}
            value={nextItem.answered_item_count}
          />
          <div className="prompt-card" aria-label="Source-language prompt">
            {nextItem.source_text}
          </div>
          <form
            className="form-stack"
            onSubmit={(event) => {
              event.preventDefault();
              void submitAnswer();
            }}
          >
            <TextInput
              id="delayed-answer"
              inputRef={answerRef}
              label="Target-language answer"
              onChange={setAnswer}
              onEnter={submitAnswer}
              value={answer}
            />
            <PrimaryButton
              disabled={actionState === "submitting" || !answer.trim()}
              type="submit"
            >
              {actionState === "submitting" ? "Recording..." : "Submit Response"}
            </PrimaryButton>
          </form>
        </SurfaceCard>
      ) : null}

      {mode === "recorded" && lastAttempt ? (
        <SurfaceCard className="study-card">
          <div className="study-meta">
            <StatusBadge>Response Recorded</StatusBadge>
            <span>
              {lastAttempt.answered_item_count} /{" "}
              {lastAttempt.answered_item_count + lastAttempt.remaining_item_count}
            </span>
          </div>
          <ProgressBar
            label="Responses recorded"
            max={lastAttempt.answered_item_count + lastAttempt.remaining_item_count}
            value={lastAttempt.answered_item_count}
          />
          <InlineNotice title="Response recorded">
            Continue when you are ready for the next prompt.
          </InlineNotice>
          <div className="form-actions">
            <PrimaryButton
              disabled={actionState !== "idle"}
              onClick={continueAfterRecorded}
            >
              {lastAttempt.task_status === "completed"
                ? "View Results"
                : "Next Prompt"}
            </PrimaryButton>
          </div>
        </SurfaceCard>
      ) : null}

      {mode === "complete" && results ? (
        <SurfaceCard className="study-card">
          <div className="study-meta">
            <StatusBadge tone="success">Delayed Test Complete</StatusBadge>
            <span>Task {results.task_order}</span>
          </div>
          <h2>Delayed Test Complete</h2>
          <dl className="detail-list">
            <div>
              <dt>Accuracy</dt>
              <dd>{Math.round(results.accuracy * 100)}%</dd>
            </div>
            <div>
              <dt>Recorded</dt>
              <dd>
                {results.correct_count} of {results.total_item_count}
              </dd>
            </div>
            <div>
              <dt>Planned interval</dt>
              <dd>{formatInterval(results.planned_interval_seconds)}</dd>
            </div>
            <div>
              <dt>Actual retention</dt>
              <dd>
                Median {formatInterval(Math.round(results.median_actual_retention_seconds))}
              </dd>
            </div>
            <div>
              <dt>Range</dt>
              <dd>
                {formatInterval(results.min_actual_retention_seconds)} to{" "}
                {formatInterval(results.max_actual_retention_seconds)}
              </dd>
            </div>
            <div>
              <dt>Mean lateness</dt>
              <dd>{formatInterval(Math.round(results.mean_lateness_seconds))}</dd>
            </div>
          </dl>
          <div className="form-actions">
            <PrimaryLinkButton href="/dashboard">Return Dashboard</PrimaryLinkButton>
            <SecondaryLinkButton href={`/experiments/${results.experiment_id}`}>
              Open Experiment
            </SecondaryLinkButton>
          </div>
        </SurfaceCard>
      ) : null}
    </PageContainer>
  );
}

function findTask(
  experiments: Experiment[],
  taskId: number,
): { experiment: Experiment; task: ExperimentTask } | null {
  for (const experiment of experiments) {
    const task = experiment.tasks.find((candidate) => candidate.id === taskId);
    if (task) {
      return { experiment, task };
    }
  }
  return null;
}

function apiMessage(error: unknown, fallback: string): string {
  return error instanceof DelayedRecallApiError ? error.message : fallback;
}

function formatInterval(seconds: number): string {
  if (seconds % 86400 === 0) {
    const days = seconds / 86400;
    return `${days} ${days === 1 ? "day" : "days"}`;
  }
  if (seconds % 3600 === 0) {
    const hours = seconds / 3600;
    return `${hours} ${hours === 1 ? "hour" : "hours"}`;
  }
  if (seconds % 60 === 0) {
    const minutes = seconds / 60;
    return `${minutes} ${minutes === 1 ? "minute" : "minutes"}`;
  }
  return `${seconds} ${seconds === 1 ? "second" : "seconds"}`;
}

function formatDateTime(value: string | null): string {
  if (!value) {
    return "Not scheduled";
  }
  return new Intl.DateTimeFormat("en", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}
