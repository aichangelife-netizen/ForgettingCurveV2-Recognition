"use client";

import { useParams, useRouter } from "next/navigation";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { PrimaryButton, SecondaryButton, SecondaryLinkButton } from "@/components/ui/Buttons";
import { TextInput } from "@/components/ui/Inputs";
import { PageContainer } from "@/components/ui/PageContainer";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { EmptyState, ErrorState, InlineNotice, LoadingState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { listParticipantExperiments, type Experiment, type ExperimentTask } from "@/lib/api/experiments";
import { languagePairDirectionLabel } from "@/lib/api/languages";
import {
  LearningApiError,
  beginMasteryCheck,
  getLearningMaterials,
  getNextLearningItem,
  startTask,
  submitLearningAttempt,
  type LearningAttempt,
  type LearningMaterial,
  type LearningMaterials,
  type LearningNextItem,
} from "@/lib/api/learning";
import { useParticipantSession } from "@/lib/session/use-participant-session";

type LoadState = "loading" | "success" | "error" | "mismatch";
type Mode = "overview" | "study" | "mastery" | "complete";

export default function RealTaskStudyPage() {
  const router = useRouter();
  const params = useParams<{ taskId: string }>();
  const taskId = Number(params.taskId);
  const sessionState = useParticipantSession();
  const session = sessionState.session;
  const [loadState, setLoadState] = useState<LoadState>("loading");
  const [mode, setMode] = useState<Mode>("overview");
  const [experiment, setExperiment] = useState<Experiment | null>(null);
  const [task, setTask] = useState<ExperimentTask | null>(null);
  const [materials, setMaterials] = useState<LearningMaterials | null>(null);
  const [cardIndex, setCardIndex] = useState(0);
  const [revealed, setRevealed] = useState(false);
  const [reachedFinalCard, setReachedFinalCard] = useState(false);
  const [nextItem, setNextItem] = useState<LearningNextItem | null>(null);
  const [answer, setAnswer] = useState("");
  const [feedback, setFeedback] = useState<LearningAttempt | null>(null);
  const [promptShownAt, setPromptShownAt] = useState<number | null>(null);
  const [actionState, setActionState] = useState<
    "idle" | "starting" | "beginning" | "loading-next" | "submitting"
  >("idle");
  const [errorMessage, setErrorMessage] = useState("");
  const answerRef = useRef<HTMLInputElement | null>(null);

  const loadNext = useCallback(async (participantId: number, currentTaskId: number) => {
    setActionState("loading-next");
    const loadedNext = await getNextLearningItem(participantId, currentTaskId);
    setNextItem(loadedNext);
    setAnswer("");
    setFeedback(null);
    setTask((current) =>
      current
        ? {
            ...current,
            status: loadedNext.progress.task_status as ExperimentTask["status"],
            mastered_item_count: loadedNext.progress.mastered_item_count,
            remaining_item_count: loadedNext.progress.remaining_item_count,
            total_attempt_count: loadedNext.progress.total_attempt_count,
            correct_attempt_count: loadedNext.progress.correct_attempt_count,
            activation_review_started_at:
              loadedNext.progress.activation_review_started_at,
          }
        : current,
    );
    setMode(loadedNext.task_item_id ? "mastery" : "complete");
    setActionState("idle");
  }, []);

  const loadLearningState = useCallback(
    async (participantId: number, currentTaskId: number, statusHint?: string) => {
      const loadedMaterials = await getLearningMaterials(participantId, currentTaskId);
      setMaterials(loadedMaterials);
      setReachedFinalCard(loadedMaterials.materials.length <= 1);
      const effectiveStatus = loadedMaterials.activation_review_started_at
        ? "activation_review"
        : (statusHint ?? "learning");
      if (effectiveStatus === "activation_review") {
        setMode("complete");
        return;
      }
      if (loadedMaterials.mastery_check_started_at) {
        await loadNext(participantId, currentTaskId);
        return;
      }
      setMode("study");
    },
    [loadNext],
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
    listParticipantExperiments(sessionState.session.participantId)
      .then(async (experiments) => {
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
        setLoadState("success");
        if (
          located.task.status === "learning" ||
          located.task.status === "activation_review"
        ) {
          await loadLearningState(
            sessionState.session!.participantId,
            located.task.id,
            located.task.status,
          );
        } else {
          setMode("overview");
        }
      })
      .catch(() => {
        if (!ignore) {
          setLoadState("error");
        }
      });

    return () => {
      ignore = true;
    };
  }, [loadLearningState, router, sessionState, taskId]);

  useEffect(() => {
    if (mode === "mastery" && !feedback) {
      answerRef.current?.focus();
    }
  }, [mode, feedback, nextItem?.task_item_id]);

  useEffect(() => {
    if (mode === "mastery" && nextItem?.task_item_id && !feedback) {
      setPromptShownAt(performance.now());
    }
  }, [mode, nextItem?.task_item_id, feedback]);

  const currentCard = materials?.materials[cardIndex] ?? null;
  async function startLearning() {
    if (!session || !task || actionState !== "idle") {
      return;
    }
    setActionState("starting");
    setErrorMessage("");
    try {
      const summary = await startTask(session.participantId, task.id);
      setTask((current) =>
        current ? { ...current, status: "learning", started_at: summary.progress.started_at } : current,
      );
      const loadedMaterials = await getLearningMaterials(session.participantId, task.id);
      setMaterials(loadedMaterials);
      setCardIndex(0);
      setRevealed(false);
      setReachedFinalCard(loadedMaterials.materials.length <= 1);
      setMode("study");
    } catch (error) {
      setErrorMessage(apiMessage(error, "Task could not be started."));
    } finally {
      setActionState("idle");
    }
  }

  async function beginCheck() {
    if (!session || !task || actionState !== "idle") {
      return;
    }
    setActionState("beginning");
    setErrorMessage("");
    try {
      await beginMasteryCheck(session.participantId, task.id);
      await loadNext(session.participantId, task.id);
    } catch (error) {
      setErrorMessage(apiMessage(error, "Mastery check could not begin."));
    } finally {
      setActionState("idle");
    }
  }

  async function submitAnswer() {
    if (
      !session ||
      !task ||
      !nextItem?.task_item_id ||
      feedback ||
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
      const result = await submitLearningAttempt(session.participantId, task.id, {
        task_item_id: nextItem.task_item_id,
        user_answer: answer,
        response_time_ms: elapsedMs,
      });
      setFeedback(result);
      setTask((current) =>
        current
          ? {
              ...current,
              status: result.task_status as ExperimentTask["status"],
              mastered_item_count: result.mastered_item_count,
              remaining_item_count: result.remaining_item_count,
              total_attempt_count: result.progress.total_attempt_count,
              correct_attempt_count: result.progress.correct_attempt_count,
              activation_review_started_at:
                result.progress.activation_review_started_at,
            }
          : current,
      );
    } catch (error) {
      setErrorMessage(apiMessage(error, "Learning attempt could not be saved."));
    } finally {
      setActionState("idle");
    }
  }

  async function continueMastery() {
    if (!session || !task || actionState !== "idle") {
      return;
    }
    if (feedback?.remaining_item_count === 0 || feedback?.task_status === "activation_review") {
      setMode("complete");
      setFeedback(null);
      return;
    }
    await loadNext(session.participantId, task.id);
  }

  function nextStudyCard() {
    if (!materials) {
      return;
    }
    setRevealed(false);
    setCardIndex((current) => {
      const nextIndex = Math.min(current + 1, materials.materials.length - 1);
      if (nextIndex === materials.materials.length - 1) {
        setReachedFinalCard(true);
      }
      return nextIndex;
    });
  }

  function previousStudyCard() {
    setRevealed(false);
    setCardIndex((current) => Math.max(current - 1, 0));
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
        <LoadingState label="Loading task..." />
      </PageContainer>
    );
  }

  if (loadState === "mismatch") {
    return (
      <PageContainer>
        <EmptyState
          title="Task unavailable"
          description="This browser session cannot open that task."
        />
      </PageContainer>
    );
  }

  if (loadState === "error" || !experiment || !task) {
    return (
      <PageContainer>
        <ErrorState message="Task could not be loaded." />
      </PageContainer>
    );
  }

  return (
    <PageContainer size="narrow">
      <SectionHeader
        eyebrow="Task learning"
        title={languagePairDirectionLabel(experiment.language_pair)}
        description={`Task ${task.task_order}, ${formatInterval(task.interval_seconds)} retention interval.`}
      />

      {errorMessage ? (
        <InlineNotice title="Learning update failed" tone="warning">
          {errorMessage}
        </InlineNotice>
      ) : null}

      {mode === "overview" ? (
        <SurfaceCard className="study-card">
          <div className="study-meta">
            <StatusBadge tone={badgeTone(task.status)}>
              {formatStatus(task.status)}
            </StatusBadge>
            <span>{task.assigned_item_count} assigned items</span>
          </div>
          <dl className="detail-list">
            <div>
              <dt>Task</dt>
              <dd>Task {task.task_order}</dd>
            </div>
            <div>
              <dt>Retention interval</dt>
              <dd>{formatInterval(task.interval_seconds)}</dd>
            </div>
            <div>
              <dt>Stage</dt>
              <dd>Learning only. Delayed testing and retention timing start in a later stage.</dd>
            </div>
          </dl>
          <div className="form-actions">
            {task.status === "ready" ? (
              <PrimaryButton
                disabled={actionState !== "idle"}
                onClick={startLearning}
              >
                {actionState === "starting" ? "Starting..." : "Start Task"}
              </PrimaryButton>
            ) : null}
            {task.status === "locked" ? (
              <InlineNotice title="Locked task" tone="warning">
                This task is not available for learning yet.
              </InlineNotice>
            ) : null}
            <SecondaryLinkButton href={`/experiments/${experiment.id}`}>
              Return to Experiment
            </SecondaryLinkButton>
          </div>
        </SurfaceCard>
      ) : null}

      {mode === "study" && materials && currentCard ? (
        <StudyCardPass
          card={currentCard}
          cardIndex={cardIndex}
          materials={materials.materials}
          onBeginCheck={beginCheck}
          onNext={nextStudyCard}
          onPrevious={previousStudyCard}
          onReveal={() => setRevealed(true)}
          reachedFinalCard={reachedFinalCard}
          revealed={revealed}
          actionPending={actionState !== "idle"}
        />
      ) : null}

      {mode === "mastery" && nextItem?.task_item_id ? (
        <SurfaceCard className="study-card">
          <div className="study-meta">
            <StatusBadge tone="priority">Mastery Check</StatusBadge>
            <span>
              {nextItem.progress.mastered_item_count} / {nextItem.progress.item_count} mastered
            </span>
          </div>
          <ProgressBar
            label="Mastery progress"
            max={nextItem.progress.item_count}
            value={nextItem.progress.mastered_item_count}
          />
          <div className="prompt-card" aria-label="Source-language prompt">
            {nextItem.source_text}
          </div>
          <form
            className="form-stack"
            onSubmit={(event) => {
              event.preventDefault();
              if (feedback) {
                void continueMastery();
              } else {
                void submitAnswer();
              }
            }}
          >
            <TextInput
              id="mastery-answer"
              inputRef={answerRef}
              label="Target-language answer"
              onChange={setAnswer}
              onEnter={feedback ? continueMastery : submitAnswer}
              value={answer}
            />
            {feedback ? (
              <div
                className={`feedback-panel ${feedback.is_correct ? "correct" : "incorrect"}`}
                role="status"
              >
                <strong>{feedback.is_correct ? "Correct" : "Incorrect"}</strong>
                <span>Canonical answer: {feedback.canonical_target_text}</span>
                <span>
                  Consecutive correct: {feedback.consecutive_correct_count} /{" "}
                  {feedback.mastery_threshold}
                </span>
              </div>
            ) : null}
            <PrimaryButton
              disabled={actionState === "submitting" || (!feedback && !answer.trim())}
              type="submit"
            >
              {feedback ? "Continue" : actionState === "submitting" ? "Submitting..." : "Submit"}
            </PrimaryButton>
          </form>
        </SurfaceCard>
      ) : null}

      {mode === "complete" ? (
        <SurfaceCard className="study-card">
          <div className="study-meta">
            <StatusBadge tone="success">Activation Review Pending</StatusBadge>
            <span>Task {task.task_order}</span>
          </div>
          <h2>Task Learning Complete</h2>
          <p className="lede">
            Activation Review is the next step. Confirming items there starts
            their retention intervals.
          </p>
          <div className="form-actions">
            <PrimaryButton onClick={() => router.push(`/tasks/${task.id}/activation`)}>
              Continue to Activation Review
            </PrimaryButton>
            <SecondaryLinkButton href={`/experiments/${experiment.id}`}>
              Return to Experiment
            </SecondaryLinkButton>
          </div>
        </SurfaceCard>
      ) : null}
    </PageContainer>
  );
}

function StudyCardPass({
  card,
  cardIndex,
  materials,
  onBeginCheck,
  onNext,
  onPrevious,
  onReveal,
  reachedFinalCard,
  revealed,
  actionPending,
}: {
  card: LearningMaterial;
  cardIndex: number;
  materials: LearningMaterial[];
  onBeginCheck: () => void;
  onNext: () => void;
  onPrevious: () => void;
  onReveal: () => void;
  reachedFinalCard: boolean;
  revealed: boolean;
  actionPending: boolean;
}) {
  return (
    <SurfaceCard className="study-card">
      <div className="study-meta">
        <StatusBadge>Study Cards</StatusBadge>
        <span>
          Card {cardIndex + 1} of {materials.length}
        </span>
      </div>
      <ProgressBar label="Card progress" max={materials.length} value={cardIndex + 1} />
      <div className="prompt-card" aria-label="Source-language word">
        {card.source_text_snapshot}
      </div>
      {revealed ? (
        <div className="feedback-panel neutral" role="status">
          <strong>Canonical answer</strong>
          <span>{card.canonical_target_text_snapshot}</span>
        </div>
      ) : null}
      <div className="form-actions">
        <PrimaryButton disabled={revealed} onClick={onReveal}>
          Show Answer
        </PrimaryButton>
        <SecondaryButton disabled={cardIndex === 0} onClick={onPrevious}>
          Previous
        </SecondaryButton>
        <SecondaryButton
          disabled={cardIndex === materials.length - 1}
          onClick={onNext}
        >
          Next
        </SecondaryButton>
        {reachedFinalCard ? (
          <PrimaryButton disabled={actionPending} onClick={onBeginCheck}>
            {actionPending ? "Beginning..." : "Begin Mastery Check"}
          </PrimaryButton>
        ) : null}
      </div>
    </SurfaceCard>
  );
}

function findTask(experiments: Experiment[], taskId: number) {
  for (const experiment of experiments) {
    const task = experiment.tasks.find((candidate) => candidate.id === taskId);
    if (task) {
      return { experiment, task };
    }
  }
  return null;
}

function apiMessage(error: unknown, fallback: string): string {
  return error instanceof LearningApiError ? error.message : fallback;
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

function formatStatus(status: string): string {
  return status
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function badgeTone(status: string): "neutral" | "success" | "warning" | "priority" {
  if (status === "active" || status === "ready" || status === "completed") {
    return "success";
  }
  if (status === "draft" || status === "waiting" || status === "locked") {
    return "warning";
  }
  if (status === "due" || status === "testing") {
    return "priority";
  }
  return "neutral";
}
