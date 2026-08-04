"use client";

import { useParams, useRouter } from "next/navigation";
import React, { useEffect, useState } from "react";
import { PrimaryLinkButton, SecondaryLinkButton } from "@/components/ui/Buttons";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { getTaskSchedule, type TaskSchedule } from "@/lib/api/activation";
import { languagePairDirectionLabel } from "@/lib/api/languages";
import { useParticipantSession } from "@/lib/session/use-participant-session";

export default function WaitingTaskPage() {
  const router = useRouter();
  const params = useParams<{ taskId: string }>();
  const taskId = Number(params.taskId);
  const sessionState = useParticipantSession();
  const session = sessionState.session;
  const [schedule, setSchedule] = useState<TaskSchedule | null>(null);
  const [loadState, setLoadState] = useState<"loading" | "success" | "error">("loading");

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
    async function loadSchedule() {
      try {
        const loadedSchedule = await getTaskSchedule(
          sessionState.session!.participantId,
          taskId,
        );
        if (!ignore) {
          setSchedule(loadedSchedule);
          setLoadState("success");
        }
      } catch {
        if (!ignore) {
          setLoadState("error");
        }
      }
    }

    void loadSchedule();
    const intervalId = window.setInterval(() => {
      void loadSchedule();
    }, 30_000);

    return () => {
      ignore = true;
      window.clearInterval(intervalId);
    };
  }, [router, sessionState, taskId]);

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
        <LoadingState label="Loading task schedule..." />
      </PageContainer>
    );
  }

  if (loadState === "error" || !schedule) {
    return (
      <PageContainer>
        <ErrorState message="Task schedule could not be loaded." />
      </PageContainer>
    );
  }

  return (
    <PageContainer size="narrow">
      <SectionHeader
        eyebrow="Task schedule"
        title={languagePairDirectionLabel(schedule.language_pair)}
        description={`Task ${schedule.task_order}, ${formatInterval(schedule.interval_seconds)} retention interval.`}
      />

      {schedule.delayed_test_available || schedule.status === "due" ? (
        <SurfaceCard className="study-card">
          <div className="study-meta">
            <StatusBadge tone="priority">Delayed Test Due</StatusBadge>
            <span>Task {schedule.task_order}</span>
          </div>
          <h2>Delayed Test Due</h2>
          <p className="lede">
            This no-feedback recall task is due. Start when you are ready to
            answer every prompt in one sitting.
          </p>
          <div className="form-actions">
            <PrimaryLinkButton href={`/tasks/${schedule.task_id}/test`}>
              Start Delayed Test
            </PrimaryLinkButton>
            <SecondaryLinkButton href="/dashboard">Return to Dashboard</SecondaryLinkButton>
          </div>
        </SurfaceCard>
      ) : schedule.status === "testing" ? (
        <SurfaceCard className="study-card">
          <div className="study-meta">
            <StatusBadge tone="priority">Delayed Test In Progress</StatusBadge>
            <span>Task {schedule.task_order}</span>
          </div>
          <h2>Continue Delayed Test</h2>
          <p className="lede">
            The backend will resume the first unanswered prompt.
          </p>
          <div className="form-actions">
            <PrimaryLinkButton href={`/tasks/${schedule.task_id}/test`}>
              Continue Delayed Test
            </PrimaryLinkButton>
            <SecondaryLinkButton href={`/experiments/${schedule.experiment_id}`}>
              Open Experiment
            </SecondaryLinkButton>
          </div>
        </SurfaceCard>
      ) : schedule.status === "completed" ? (
        <SurfaceCard className="study-card">
          <div className="study-meta">
            <StatusBadge tone="success">Task Complete</StatusBadge>
            <span>Task {schedule.task_order}</span>
          </div>
          <h2>Delayed Test Results</h2>
          <p className="lede">
            Aggregate delayed-test results are available for this completed task.
          </p>
          <div className="form-actions">
            <PrimaryLinkButton href={`/tasks/${schedule.task_id}/test`}>
              View Task Results
            </PrimaryLinkButton>
            <SecondaryLinkButton href={`/experiments/${schedule.experiment_id}`}>
              Open Experiment
            </SecondaryLinkButton>
          </div>
        </SurfaceCard>
      ) : (
        <SurfaceCard className="study-card">
          <div className="study-meta">
            <StatusBadge tone="warning">Waiting</StatusBadge>
            <span>{formatRemaining(schedule.remaining_seconds)} remaining</span>
          </div>
          <dl className="detail-list">
            <div>
              <dt>Activated</dt>
              <dd>{formatDateTime(schedule.activated_at)}</dd>
            </div>
            <div>
              <dt>Due</dt>
              <dd>{formatDateTime(schedule.due_at)}</dd>
            </div>
            <div>
              <dt>Retention interval</dt>
              <dd>{formatInterval(schedule.interval_seconds)}</dd>
            </div>
            <div>
              <dt>Items</dt>
              <dd>{schedule.total_item_count}</dd>
            </div>
          </dl>
          <p className="lede">
            You may leave and return. The backend schedule is authoritative for
            when this task becomes due.
          </p>
          <div className="form-actions">
            <PrimaryLinkButton href="/dashboard">Dashboard</PrimaryLinkButton>
            <SecondaryLinkButton href={`/experiments/${schedule.experiment_id}`}>
              Open Experiment
            </SecondaryLinkButton>
          </div>
        </SurfaceCard>
      )}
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

function formatRemaining(seconds: number): string {
  if (seconds <= 0) {
    return "0 seconds";
  }
  const minutes = Math.floor(seconds / 60);
  const remainingSeconds = seconds % 60;
  if (minutes === 0) {
    return `${remainingSeconds} ${remainingSeconds === 1 ? "second" : "seconds"}`;
  }
  return `${minutes} ${minutes === 1 ? "minute" : "minutes"} ${remainingSeconds} ${remainingSeconds === 1 ? "second" : "seconds"}`;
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
