"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import React, { useEffect, useMemo, useState } from "react";
import { PrimaryButton, PrimaryLinkButton, SecondaryButton, SecondaryLinkButton } from "@/components/ui/Buttons";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { EmptyState, ErrorState, InlineNotice, LoadingState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import {
  CurveApiError,
  fitCurveForExperiment,
  getCurveEligibility,
  type CurveEligibility,
  type CurveModel,
} from "@/lib/api/curves";
import {
  getDelayedTestProgress,
  getDelayedTestResults,
  type DelayedTestResults,
  type DelayedTestState,
} from "@/lib/api/delayed-recall";
import {
  ExperimentApiError,
  activateExperiment,
  cancelExperiment,
  getExperiment,
  type Experiment,
  type ExperimentTask,
} from "@/lib/api/experiments";
import { languagePairDirectionLabel } from "@/lib/api/languages";
import { useParticipantSession } from "@/lib/session/use-participant-session";

export default function ParticipantExperimentDetailPage() {
  const router = useRouter();
  const params = useParams<{ experimentId: string }>();
  const sessionState = useParticipantSession();
  const session = sessionState.session;
  const experimentId = Number(params.experimentId);
  const [experiment, setExperiment] = useState<Experiment | null>(null);
  const [loadState, setLoadState] = useState<
    "loading" | "success" | "error" | "mismatch"
  >("loading");
  const [message, setMessage] = useState("");
  const [curveEligibility, setCurveEligibility] = useState<CurveEligibility | null>(null);
  const [actionState, setActionState] = useState<"idle" | "activating" | "cancelling" | "fitting">(
    "idle",
  );

  useEffect(() => {
    if (sessionState.status !== "ready") {
      return;
    }
    if (!sessionState.session) {
      router.replace("/");
      return;
    }
    if (!Number.isInteger(experimentId) || experimentId <= 0) {
      setLoadState("error");
      return;
    }

    let ignore = false;

    getExperiment(experimentId)
      .then((loadedExperiment) => {
        if (ignore) {
          return;
        }
        if (loadedExperiment.participant_id !== sessionState.session?.participantId) {
          setExperiment(null);
          setLoadState("mismatch");
          return;
        }
        setExperiment(loadedExperiment);
        setLoadState("success");
      })
      .catch(() => {
        if (!ignore) {
          setLoadState("error");
        }
      });

    return () => {
      ignore = true;
    };
  }, [experimentId, router, sessionState]);

  useEffect(() => {
    if (
      sessionState.status !== "ready" ||
      !sessionState.session ||
      !experiment ||
      experiment.status !== "completed"
    ) {
      setCurveEligibility(null);
      return;
    }
    let ignore = false;
    getCurveEligibility(sessionState.session.participantId, experiment.id)
      .then((eligibility) => {
        if (!ignore) {
          setCurveEligibility(eligibility);
        }
      })
      .catch(() => {
        if (!ignore) {
          setCurveEligibility(null);
        }
      });
    return () => {
      ignore = true;
    };
  }, [experiment, sessionState]);

  const sortedTasks = useMemo(
    () =>
      [...(experiment?.tasks ?? [])].sort(
        (first, second) => first.task_order - second.task_order,
      ),
    [experiment],
  );

  async function activateDraft() {
    if (!experiment || actionState !== "idle") {
      return;
    }
    const confirmed = window.confirm(
      "Activate this experiment and freeze its vocabulary assignment?",
    );
    if (!confirmed) {
      return;
    }
    setActionState("activating");
    setMessage("");
    try {
      setExperiment(await activateExperiment(experiment.id));
      setMessage("Experiment activated. Vocabulary assignment is now frozen.");
    } catch (error) {
      setMessage(apiMessage(error, "Experiment could not be activated."));
    } finally {
      setActionState("idle");
    }
  }

  async function cancelCurrentExperiment() {
    if (!experiment || actionState !== "idle") {
      return;
    }
    setActionState("cancelling");
    setMessage("");
    try {
      setExperiment(await cancelExperiment(experiment.id));
      setMessage("Experiment cancelled.");
    } catch (error) {
      setMessage(apiMessage(error, "Experiment could not be cancelled."));
    } finally {
      setActionState("idle");
    }
  }

  async function generateCurve() {
    if (!experiment || !session || actionState !== "idle") {
      return;
    }
    const confirmed = window.confirm(
      "Generate a personal curve from all eligible delayed-recall observations for this language pair?",
    );
    if (!confirmed) {
      return;
    }
    setActionState("fitting");
    setMessage("");
    try {
      const curve: CurveModel = await fitCurveForExperiment(
        session.participantId,
        experiment.id,
      );
      router.push(`/curves/${curve.id}`);
    } catch (error) {
      setMessage(curveApiMessage(error, "Personal curve could not be generated."));
    } finally {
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
        <LoadingState label="Loading experiment..." />
      </PageContainer>
    );
  }

  if (loadState === "mismatch") {
    return (
      <PageContainer>
        <EmptyState
          title="Experiment unavailable"
          description="This browser session cannot open that participant experiment."
        />
        <div className="form-actions">
          <SecondaryLinkButton href="/dashboard">Back to dashboard</SecondaryLinkButton>
        </div>
      </PageContainer>
    );
  }

  if (loadState === "error" || !experiment) {
    return (
      <PageContainer>
        <ErrorState message="Experiment could not be loaded." />
      </PageContainer>
    );
  }

  return (
    <PageContainer size="wide">
      <SectionHeader
        eyebrow="Participant experiment"
        title={`Experiment ${experiment.id}`}
        description={`${languagePairDirectionLabel(experiment.language_pair)}, ${experiment.task_count} tasks, ${experiment.items_per_task} item${experiment.items_per_task === 1 ? "" : "s"} per task.`}
      />

      <div className="summary-grid" aria-label="Experiment summary">
        <SurfaceCard>
          <p className="eyebrow">Status</p>
          <StatusBadge tone={badgeTone(experiment.status)}>{formatStatus(experiment.status)}</StatusBadge>
        </SurfaceCard>
        <SurfaceCard>
          <p className="eyebrow">Required vocabulary</p>
          <strong className="summary-number">{experiment.required_vocabulary_count}</strong>
        </SurfaceCard>
        <SurfaceCard>
          <p className="eyebrow">Available now</p>
          <strong className="summary-number">{experiment.available_vocabulary_count}</strong>
        </SurfaceCard>
        <SurfaceCard>
          <p className="eyebrow">Frozen</p>
          <strong className="summary-word">
            {experiment.assignment_frozen_at ? "Yes" : "No"}
          </strong>
        </SurfaceCard>
      </div>

      {message ? (
        <InlineNotice
          title={experiment.status === "active" ? "Experiment active" : "Update"}
          tone={message.includes("could not") ? "warning" : "success"}
        >
          {message}
        </InlineNotice>
      ) : null}

      <SurfaceCard>
        <div className="detail-header">
          <div>
            <h2>{formatStatus(experiment.status)} Tasks</h2>
            <p className="lede">
              Task rows show assignment counts and learning progress only.
              Vocabulary contents stay inside the task learning flow.
            </p>
          </div>
          <div className="row-actions">
            {experiment.status === "draft" ? (
              <PrimaryButton
                disabled={actionState !== "idle"}
                onClick={activateDraft}
              >
                {actionState === "activating" ? "Activating..." : "Activate"}
              </PrimaryButton>
            ) : null}
            {experiment.status === "draft" || experiment.status === "active" ? (
              <SecondaryButton
                disabled={actionState !== "idle"}
                onClick={cancelCurrentExperiment}
              >
                {actionState === "cancelling" ? "Cancelling..." : "Cancel"}
              </SecondaryButton>
            ) : null}
            <Link className="text-link" href="/dashboard">
              Dashboard
            </Link>
          </div>
        </div>

        {experiment.status === "completed" ? (
          <InlineNotice title="Experiment Complete" tone="success">
            Stage 9 curve estimates are pending; no model parameters are shown yet.
          </InlineNotice>
        ) : null}

        {experiment.status === "completed" ? (
          <CurveFitPanel
            actionPending={actionState === "fitting"}
            eligibility={curveEligibility}
            onGenerate={generateCurve}
          />
        ) : null}

        <TaskTable participantId={session.participantId} tasks={sortedTasks} />
      </SurfaceCard>
    </PageContainer>
  );
}

function TaskTable({
  participantId,
  tasks,
}: {
  participantId: number;
  tasks: ExperimentTask[];
}) {
  const [progressByTaskId, setProgressByTaskId] = useState<Record<number, DelayedTestState>>({});
  const [resultsByTaskId, setResultsByTaskId] = useState<Record<number, DelayedTestResults>>({});

  useEffect(() => {
    let ignore = false;
    for (const task of tasks) {
      if (task.status === "testing") {
        getDelayedTestProgress(participantId, task.id)
          .then((progress) => {
            if (!ignore) {
              setProgressByTaskId((current) => ({ ...current, [task.id]: progress }));
            }
          })
          .catch(() => undefined);
      }
      if (task.status === "completed") {
        getDelayedTestResults(participantId, task.id)
          .then((results) => {
            if (!ignore) {
              setResultsByTaskId((current) => ({ ...current, [task.id]: results }));
            }
          })
          .catch(() => undefined);
      }
    }
    return () => {
      ignore = true;
    };
  }, [participantId, tasks]);

  return (
    <div className="table-scroll">
      <table aria-label="Experiment tasks">
        <thead>
          <tr>
            <th>Task</th>
            <th>Interval</th>
            <th>Status</th>
            <th>Assigned items</th>
            <th>Learning</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          {tasks.map((task) => (
            <tr key={task.id}>
              <td>Task {task.task_order}</td>
              <td>{formatInterval(task.interval_seconds)}</td>
              <td>
                <StatusBadge tone={badgeTone(task.status)}>
                  {formatStatus(task.status)}
                </StatusBadge>
              </td>
              <td>{task.assigned_item_count}</td>
              <td>
                {task.status === "learning" || task.status === "activation_review"
                  ? `${task.mastered_item_count} / ${task.assigned_item_count} mastered`
                  : task.status === "waiting"
                    ? `Waiting until ${formatDateTime(task.due_at)}`
                  : task.status === "due"
                    ? "Delayed Test Due"
                  : task.status === "testing"
                    ? testingProgressLabel(progressByTaskId[task.id])
                  : task.status === "completed"
                    ? completedResultLabel(resultsByTaskId[task.id])
                  : "Not started"}
              </td>
              <td>
                {task.status === "ready" ? (
                  <PrimaryLinkButton href={`/tasks/${task.id}/study`}>
                    Start Learning
                  </PrimaryLinkButton>
                ) : null}
                {task.status === "learning" ? (
                  <PrimaryLinkButton href={`/tasks/${task.id}/study`}>
                    Continue Learning
                  </PrimaryLinkButton>
                ) : null}
                {task.status === "activation_review" ? (
                  <PrimaryLinkButton href={`/tasks/${task.id}/activation`}>
                    Start Activation Review
                  </PrimaryLinkButton>
                ) : null}
                {task.status === "waiting" ? (
                  <PrimaryLinkButton href={`/tasks/${task.id}/waiting`}>
                    Waiting
                  </PrimaryLinkButton>
                ) : null}
                {task.status === "due" ? (
                  <PrimaryLinkButton href={`/tasks/${task.id}/test`}>
                    Start Delayed Test
                  </PrimaryLinkButton>
                ) : null}
                {task.status === "testing" ? (
                  <PrimaryLinkButton href={`/tasks/${task.id}/test`}>
                    Continue Delayed Test
                  </PrimaryLinkButton>
                ) : null}
                {task.status === "completed" ? (
                  <PrimaryLinkButton href={`/tasks/${task.id}/test`}>
                    View Results
                  </PrimaryLinkButton>
                ) : null}
                {task.status === "locked" ? <span>Locked</span> : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function apiMessage(error: unknown, fallback: string): string {
  return error instanceof ExperimentApiError ? error.message : fallback;
}

function curveApiMessage(error: unknown, fallback: string): string {
  return error instanceof CurveApiError ? error.message : fallback;
}

function CurveFitPanel({
  actionPending,
  eligibility,
  onGenerate,
}: {
  actionPending: boolean;
  eligibility: CurveEligibility | null;
  onGenerate: () => void;
}) {
  if (!eligibility) {
    return <LoadingState label="Checking curve eligibility..." />;
  }
  if (eligibility.existing_curve_id) {
    return (
      <InlineNotice title="Personal curve available" tone="success">
        <PrimaryLinkButton href={`/curves/${eligibility.existing_curve_id}`}>
          View Personal Curve
        </PrimaryLinkButton>
      </InlineNotice>
    );
  }
  if (!eligibility.eligible) {
    return (
      <InlineNotice title="More Data Required" tone="warning">
        {eligibility.completed_time_point_count} /{" "}
        {eligibility.required_time_point_count} completed time points.{" "}
        {eligibility.reasons.join(" ")}
      </InlineNotice>
    );
  }
  return (
    <InlineNotice title="Curve Ready to Generate" tone="success">
      <PrimaryButton disabled={actionPending} onClick={onGenerate}>
        {actionPending ? "Generating..." : "Generate Personal Curve"}
      </PrimaryButton>
    </InlineNotice>
  );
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

function formatDateTime(value: string | null): string {
  if (!value) {
    return "Not scheduled";
  }
  return new Intl.DateTimeFormat("en", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function testingProgressLabel(progress: DelayedTestState | undefined): string {
  if (!progress) {
    return "Delayed test in progress";
  }
  return `${progress.answered_item_count} / ${progress.total_item_count} responses recorded`;
}

function completedResultLabel(results: DelayedTestResults | undefined): string {
  if (!results) {
    return "Results ready";
  }
  return `${Math.round(results.accuracy * 100)}% accuracy`;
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
