"use client";

import { useParams, useRouter } from "next/navigation";
import React, { useEffect, useMemo, useRef, useState } from "react";
import { PrimaryButton, PrimaryLinkButton, SecondaryLinkButton } from "@/components/ui/Buttons";
import { PageContainer } from "@/components/ui/PageContainer";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { EmptyState, ErrorState, InlineNotice, LoadingState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import {
  ActivationApiError,
  confirmActivationReviewItem,
  getActivationReview,
  type ActivationConfirm,
  type ActivationReview,
} from "@/lib/api/activation";
import { languagePairDirectionLabel } from "@/lib/api/languages";
import { useParticipantSession } from "@/lib/session/use-participant-session";

export default function ActivationReviewPage() {
  const router = useRouter();
  const params = useParams<{ taskId: string }>();
  const taskId = Number(params.taskId);
  const sessionState = useParticipantSession();
  const session = sessionState.session;
  const [review, setReview] = useState<ActivationReview | null>(null);
  const [finalConfirmation, setFinalConfirmation] = useState<ActivationConfirm | null>(null);
  const [loadState, setLoadState] = useState<"loading" | "success" | "error">("loading");
  const [actionState, setActionState] = useState<"idle" | "confirming">("idle");
  const [errorMessage, setErrorMessage] = useState("");
  const itemShownAt = useRef<number | null>(null);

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
    getActivationReview(sessionState.session.participantId, taskId)
      .then((loadedReview) => {
        if (!ignore) {
          setReview(loadedReview);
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
  }, [router, sessionState, taskId]);

  const currentItem = useMemo(
    () => review?.items.find((item) => !item.is_anchored) ?? null,
    [review],
  );
  const currentItemId = currentItem?.task_item_id ?? null;

  useEffect(() => {
    if (currentItemId) {
      itemShownAt.current = performance.now();
    }
  }, [currentItemId]);

  async function confirmCurrentItem() {
    if (!session || !review || !currentItem || actionState !== "idle") {
      return;
    }
    setActionState("confirming");
    setErrorMessage("");
    try {
      const elapsedMs = itemShownAt.current
        ? Math.max(0, Math.round(performance.now() - itemShownAt.current))
        : undefined;
      const confirmation = await confirmActivationReviewItem(
        session.participantId,
        review.task_id,
        {
          task_item_id: currentItem.task_item_id,
          response_time_ms: elapsedMs,
        },
      );
      if (confirmation.remaining_item_count === 0) {
        setFinalConfirmation(confirmation);
        setReview((current) =>
          current
            ? {
                ...current,
                status: confirmation.task_status,
                anchored_item_count: confirmation.anchored_item_count,
                remaining_item_count: confirmation.remaining_item_count,
                activated_at: confirmation.task_activated_at,
                due_at: confirmation.task_due_at,
                items: current.items.map((item) =>
                  item.task_item_id === confirmation.task_item_id
                    ? {
                        ...item,
                        is_anchored: true,
                        anchor_at: confirmation.anchor_at,
                        scheduled_at: confirmation.scheduled_at,
                      }
                    : item,
                ),
              }
            : current,
        );
      } else {
        setReview(await getActivationReview(session.participantId, review.task_id));
      }
    } catch (error) {
      setErrorMessage(apiMessage(error, "Activation review could not be confirmed."));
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
        <LoadingState label="Loading activation review..." />
      </PageContainer>
    );
  }

  if (loadState === "error" || !review) {
    return (
      <PageContainer>
        <ErrorState message="Activation review could not be loaded." />
      </PageContainer>
    );
  }

  const completed = review.remaining_item_count === 0 || finalConfirmation !== null;

  return (
    <PageContainer size="narrow">
      <SectionHeader
        eyebrow="Activation review"
        title={languagePairDirectionLabel(review.language_pair)}
        description={`Task ${review.task_order}, ${formatInterval(review.interval_seconds)} retention interval.`}
      />

      {errorMessage ? (
        <InlineNotice title="Activation update failed" tone="warning">
          {errorMessage}
        </InlineNotice>
      ) : null}

      {completed ? (
        <SurfaceCard className="study-card">
          <div className="study-meta">
            <StatusBadge tone="success">Waiting</StatusBadge>
            <span>{review.anchored_item_count} of {review.total_item_count} intervals started</span>
          </div>
          <h2>Activation Complete</h2>
          <p className="lede">Delayed test scheduled for {formatDateTime(review.due_at)}.</p>
          <dl className="detail-list">
            <div>
              <dt>Group due time</dt>
              <dd>{formatDateTime(review.due_at)}</dd>
            </div>
            <div>
              <dt>Activated</dt>
              <dd>{formatDateTime(review.activated_at)}</dd>
            </div>
          </dl>
          <div className="form-actions">
            <PrimaryLinkButton href="/dashboard">Return to Dashboard</PrimaryLinkButton>
            {finalConfirmation?.next_unlocked_task_id ? (
              <PrimaryLinkButton href={`/tasks/${finalConfirmation.next_unlocked_task_id}/study`}>
                Open Next Ready Task
              </PrimaryLinkButton>
            ) : null}
            <SecondaryLinkButton href={`/tasks/${review.task_id}/waiting`}>
              View Waiting Status
            </SecondaryLinkButton>
          </div>
        </SurfaceCard>
      ) : currentItem ? (
        <SurfaceCard className="study-card">
          <div className="study-meta">
            <StatusBadge tone="priority">Review Item</StatusBadge>
            <span>
              {review.anchored_item_count} of {review.total_item_count} intervals started
            </span>
          </div>
          <ProgressBar
            label="Activation progress"
            max={review.total_item_count}
            value={review.anchored_item_count}
          />
          <div className="prompt-card" aria-label="Source-language prompt">
            {currentItem.source_text}
          </div>
          <div className="feedback-panel neutral" role="status">
            <strong>Canonical answer</strong>
            <span>{currentItem.canonical_target_text}</span>
          </div>
          <InlineNotice title="Start this item's interval" tone="neutral">
            Confirming this item records the server time as its retention anchor.
          </InlineNotice>
          <form
            className="form-actions"
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                void confirmCurrentItem();
              }
            }}
            onSubmit={(event) => {
              event.preventDefault();
              void confirmCurrentItem();
            }}
          >
            <PrimaryButton disabled={actionState !== "idle"} type="submit">
              {actionState === "confirming" ? "Confirming..." : "Confirm and Start Interval"}
            </PrimaryButton>
            <SecondaryLinkButton href={`/experiments/${review.experiment_id}`}>
              Return to Experiment
            </SecondaryLinkButton>
          </form>
        </SurfaceCard>
      ) : (
        <EmptyState
          title="No review item available"
          description="Activation review has no unanchored items to show."
        />
      )}
    </PageContainer>
  );
}

function apiMessage(error: unknown, fallback: string): string {
  return error instanceof ActivationApiError ? error.message : fallback;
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
