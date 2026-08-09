"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import { PrimaryLinkButton, SecondaryButton, SecondaryLinkButton } from "@/components/ui/Buttons";
import { NextDelayedTestCountdown } from "@/components/ui/NextDelayedTestCountdown";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { getCurveEligibility, type CurveEligibility } from "@/lib/api/curves";
import { listParticipantExperiments, type Experiment } from "@/lib/api/experiments";
import { languagePairDirectionLabel } from "@/lib/api/languages";
import { clearParticipantSession } from "@/lib/session/participant-session";
import { useParticipantSession } from "@/lib/session/use-participant-session";
import { formatJapanDateTime } from "@/lib/time";

export default function DashboardPage() {
  const router = useRouter();
  const sessionState = useParticipantSession();
  const session = sessionState.session;
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [curveEligibilityByExperimentId, setCurveEligibilityByExperimentId] =
    useState<Record<number, CurveEligibility>>({});
  const [loadState, setLoadState] = useState<"idle" | "loading" | "success" | "error">(
    "idle",
  );

  const refreshExperiments = useCallback(
    async (participantId: number, showLoading = false) => {
      if (showLoading) {
        setLoadState("loading");
      }
      const loadedExperiments = await listParticipantExperiments(participantId);
      setExperiments(loadedExperiments);
      setLoadState("success");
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

    let ignore = false;
    setLoadState("loading");
    refreshExperiments(sessionState.session.participantId)
      .then(() => {
        if (!ignore) {
          setLoadState("success");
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
  }, [refreshExperiments, router, sessionState]);

  useEffect(() => {
    if (!session || experiments.length === 0) {
      setCurveEligibilityByExperimentId({});
      return;
    }
    let ignore = false;
    for (const experiment of experiments) {
      if (experiment.status === "completed") {
        getCurveEligibility(session.participantId, experiment.id)
          .then((eligibility) => {
            if (!ignore) {
              setCurveEligibilityByExperimentId((current) => ({
                ...current,
                [experiment.id]: eligibility,
              }));
            }
          })
          .catch(() => undefined);
      }
    }
    return () => {
      ignore = true;
    };
  }, [experiments, session]);

  const currentExperiment = useMemo(
    () =>
      experiments.find(
        (experiment) =>
          experiment.status === "draft" || experiment.status === "active",
      ) ?? null,
    [experiments],
  );
  const historicalExperiments = experiments.filter(
    (experiment) => experiment.id !== currentExperiment?.id,
  );
  const priorityTask = useMemo(() => {
    if (!currentExperiment) {
      return null;
    }
    return (
      currentExperiment.tasks.find((task) => task.status === "testing") ??
      currentExperiment.tasks.find((task) => task.status === "due") ??
      currentExperiment.tasks.find((task) => task.status === "activation_review") ??
      currentExperiment.tasks.find((task) => task.status === "learning") ??
      currentExperiment.tasks.find((task) => task.status === "ready") ??
      currentExperiment.tasks.find((task) => task.status === "waiting") ??
      null
    );
  }, [currentExperiment]);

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

  function forgetSession() {
    clearParticipantSession();
    router.push("/");
  }

  return (
    <PageContainer size="wide">
      <SectionHeader
        eyebrow="Participant dashboard"
        title={session.displayName}
        description={`Participant Code ${session.participantCode}`}
      />

      <div className="summary-grid" aria-label="Participant summary">
        <SurfaceCard>
          <p className="eyebrow">Participant ID</p>
          <strong className="summary-number">{session.participantId}</strong>
        </SurfaceCard>
        <SurfaceCard>
          <p className="eyebrow">Experiments</p>
          <strong className="summary-number">{experiments.length}</strong>
        </SurfaceCard>
        <SurfaceCard>
          <p className="eyebrow">Current</p>
          <strong className="summary-word">
            {currentExperiment ? formatStatus(currentExperiment.status) : "None"}
          </strong>
        </SurfaceCard>
        <SurfaceCard>
          <p className="eyebrow">Session source</p>
          <strong className="summary-word">Browser</strong>
        </SurfaceCard>
      </div>

      {loadState === "loading" || loadState === "idle" ? (
        <LoadingState label="Loading experiments..." />
      ) : null}

      {loadState === "error" ? (
        <ErrorState message="Participant experiments could not be loaded." />
      ) : null}

      {loadState === "success" && experiments.length === 0 ? (
        <EmptyState
          title="No experiments yet"
          description="Create a persisted draft once active vocabulary is available for a language pair."
        />
      ) : null}

      {loadState === "success" && currentExperiment ? (
        <SurfaceCard>
          <div className="detail-header">
            <div>
              <p className="eyebrow">Current experiment</p>
              <h2>{languagePairDirectionLabel(currentExperiment.language_pair)}</h2>
              <p className="lede">
                {currentExperiment.task_count} tasks,{" "}
                {currentExperiment.items_per_task} item
                {currentExperiment.items_per_task === 1 ? "" : "s"} per task.
              </p>
              {priorityTask ? (
                <p className="lede">
                  Current task: Task {priorityTask.task_order},{" "}
                  {taskActionLabel(priorityTask.status)}.
                </p>
              ) : null}
            </div>
            <StatusBadge tone={badgeTone(currentExperiment.status)}>
              {formatStatus(currentExperiment.status)}
            </StatusBadge>
          </div>
          <NextDelayedTestCountdown
            onDue={() => void refreshExperiments(session.participantId)}
            tasks={currentExperiment.tasks}
          />
          <div className="task-grid">
            {currentExperiment.tasks.map((task) => (
              <article className="task-card" key={task.id}>
                <div className="task-card-topline">
                  <p className="eyebrow">Task {task.task_order}</p>
                  <StatusBadge tone={badgeTone(task.status)}>
                    {formatStatus(task.status)}
                  </StatusBadge>
                </div>
                <h3>{task.assigned_item_count} assigned items</h3>
                <dl className="task-facts">
                  <div>
                    <dt>Retention interval</dt>
                    <dd>{formatInterval(task.interval_seconds)}</dd>
                  </div>
                  <div>
                    <dt>Learning</dt>
                    <dd>
                      {task.status === "learning" ||
                      task.status === "activation_review"
                        ? `${task.mastered_item_count} / ${task.assigned_item_count} mastered`
                        : task.status === "waiting"
                          ? `Waiting until ${formatJapanDateTime(task.due_at)}`
                        : task.status === "testing"
                          ? "Delayed test in progress"
                        : task.status === "completed"
                          ? "Results ready"
                        : taskActionLabel(task.status)}
                    </dd>
                  </div>
                </dl>
                {task.status === "learning" ? (
                  <PrimaryLinkButton href={`/tasks/${task.id}/study`}>
                    Continue Learning
                  </PrimaryLinkButton>
                ) : null}
                {task.status === "ready" ? (
                  <PrimaryLinkButton href={`/tasks/${task.id}/study`}>
                    Start Learning
                  </PrimaryLinkButton>
                ) : null}
                {task.status === "activation_review" ? (
                  <PrimaryLinkButton href={`/tasks/${task.id}/activation`}>
                    Continue Activation Review
                  </PrimaryLinkButton>
                ) : null}
                {task.status === "waiting" ? (
                  <PrimaryLinkButton href={`/tasks/${task.id}/waiting`}>
                    Waiting until {formatJapanDateTime(task.due_at)}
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
              </article>
            ))}
          </div>
          <div className="form-actions">
            <PrimaryLinkButton href={`/experiments/${currentExperiment.id}`}>
              Open Experiment
            </PrimaryLinkButton>
          </div>
        </SurfaceCard>
      ) : null}

      {loadState === "success" && historicalExperiments.length > 0 ? (
        <SurfaceCard>
          <h2>Experiment History</h2>
          <div className="table-scroll">
            <table aria-label="Experiment history">
              <thead>
                <tr>
                  <th>Experiment</th>
                  <th>Language pair</th>
                  <th>Status</th>
                  <th>Tasks</th>
                  <th>Vocabulary</th>
                </tr>
              </thead>
              <tbody>
                {historicalExperiments.map((experiment) => (
                  <tr key={experiment.id}>
                    <td>
                      <Link className="text-link" href={`/experiments/${experiment.id}`}>
                        Experiment {experiment.id}
                      </Link>
                    </td>
                    <td>{languagePairDirectionLabel(experiment.language_pair)}</td>
                    <td>
                      <StatusBadge tone={badgeTone(experiment.status)}>
                        {formatStatus(experiment.status)}
                      </StatusBadge>
                      {experiment.status === "completed" ? (
                        <span className="table-note">
                          {curveDashboardLabel(curveEligibilityByExperimentId[experiment.id])}
                        </span>
                      ) : null}
                    </td>
                    <td>
                      {completedTaskCount(experiment)} / {experiment.task_count} completed
                    </td>
                    <td>{experiment.required_vocabulary_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </SurfaceCard>
      ) : null}

      <SurfaceCard>
        <div className="form-actions">
          {currentExperiment ? null : (
            <PrimaryLinkButton href="/experiments/new">
              Create New Experiment
            </PrimaryLinkButton>
          )}
          <SecondaryLinkButton href="/participant/switch">
            Switch Participant
          </SecondaryLinkButton>
          <SecondaryButton onClick={forgetSession}>
            Forget This Browser Session
          </SecondaryButton>
          <Link className="text-link" href="/demo/dashboard">
            View demo dashboard
          </Link>
        </div>
      </SurfaceCard>
    </PageContainer>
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

function taskActionLabel(status: string): string {
  if (status === "testing") {
    return "Continue Delayed Test";
  }
  if (status === "due") {
    return "Delayed Test Due";
  }
  if (status === "activation_review") {
    return "Continue Activation Review";
  }
  if (status === "learning") {
    return "Continue Learning";
  }
  if (status === "ready") {
    return "Start Learning";
  }
  if (status === "waiting") {
    return "Waiting";
  }
  if (status === "locked") {
    return "Locked";
  }
  if (status === "completed") {
    return "View Results";
  }
  return formatStatus(status);
}

function completedTaskCount(experiment: Experiment): number {
  return experiment.tasks.filter((task) => task.status === "completed").length;
}

function curveDashboardLabel(eligibility: CurveEligibility | undefined): string {
  if (!eligibility) {
    return "Checking curve eligibility";
  }
  if (eligibility.existing_curve_id) {
    return "View Personal Curve";
  }
  if (eligibility.eligible) {
    return "Curve Ready to Generate";
  }
  return "More Data Required";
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
