import Link from "next/link";
import React from "react";
import { CurveVisualization } from "@/components/ui/CurveVisualization";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { EmptyState, ErrorState, InlineNotice } from "@/components/ui/States";
import {
  getResearchExperiment,
  type ResearchExperiment,
  type ResearchTaskSummary,
} from "@/lib/api/research";

type PageProps = {
  params: Promise<{
    experimentId: string;
  }>;
};

export default async function ExperimentDetailPage({ params }: PageProps) {
  const { experimentId } = await params;
  const numericExperimentId = Number(experimentId);

  if (!Number.isInteger(numericExperimentId) || numericExperimentId <= 0) {
    return <ExperimentNotFound />;
  }

  let experiment: ResearchExperiment;
  try {
    experiment = await getResearchExperiment(numericExperimentId);
  } catch (error) {
    if (isNotFound(error)) {
      return <ExperimentNotFound />;
    }
    return (
      <PageContainer>
        <ErrorState message="Research experiment data could not be loaded." />
      </PageContainer>
    );
  }

  return (
    <PageContainer size="wide">
      <Link
        className="text-link"
        href={`/research/participants/${experiment.participant.id}`}
      >
        Back to Participant
      </Link>
      <SectionHeader
        eyebrow="Research experiment"
        title={`Experiment ${experiment.id}`}
        description={`${experiment.participant.display_name} · ${experiment.language_pair.display_name}`}
      />

      <SurfaceCard>
        <dl className="summary-definition-grid">
          <div>
            <dt>Participant</dt>
            <dd>{experiment.participant.display_name}</dd>
          </div>
          <div>
            <dt>Participant Code</dt>
            <dd>{experiment.participant.participant_code}</dd>
          </div>
          <div>
            <dt>Experiment status</dt>
            <dd>{experiment.status}</dd>
          </div>
          <div>
            <dt>Language pair</dt>
            <dd>{experiment.language_pair.display_name}</dd>
          </div>
          <div>
            <dt>Created</dt>
            <dd>{formatDateTime(experiment.created_at)}</dd>
          </div>
          <div>
            <dt>Activated</dt>
            <dd>{formatDateTime(experiment.activated_at)}</dd>
          </div>
          <div>
            <dt>Completed</dt>
            <dd>{formatDateTime(experiment.completed_at)}</dd>
          </div>
          <div>
            <dt>Task count</dt>
            <dd>{experiment.task_count}</dd>
          </div>
          <div>
            <dt>Items per task</dt>
            <dd>{experiment.items_per_task}</dd>
          </div>
          <div>
            <dt>Required vocabulary</dt>
            <dd>{experiment.required_vocabulary_count}</dd>
          </div>
          <div>
            <dt>Random seed</dt>
            <dd>{experiment.random_seed}</dd>
          </div>
          <div>
            <dt>Frozen assignment</dt>
            <dd>{formatDateTime(experiment.assignment_frozen_at)}</dd>
          </div>
        </dl>
      </SurfaceCard>

      <SurfaceCard>
        <h2>Aggregate Counts</h2>
        <dl className="summary-definition-grid">
          <div>
            <dt>Completed tasks</dt>
            <dd>
              {experiment.summary.completed_task_count} / {experiment.task_count}
            </dd>
          </div>
          <div>
            <dt>Learning attempts</dt>
            <dd>{experiment.summary.learning_attempt_count}</dd>
          </div>
          <div>
            <dt>Delayed responses</dt>
            <dd>{experiment.summary.delayed_recall_attempt_count}</dd>
          </div>
          <div>
            <dt>Valid observations</dt>
            <dd>{experiment.summary.valid_observation_count}</dd>
          </div>
          <div>
            <dt>Excluded observations</dt>
            <dd>{experiment.summary.excluded_observation_count}</dd>
          </div>
          <div>
            <dt>Delayed accuracy</dt>
            <dd>{formatRateOrUnavailable(experiment.summary.delayed_recall_accuracy)}</dd>
          </div>
          <div>
            <dt>Correct delayed responses</dt>
            <dd>{experiment.summary.correct_delayed_recall_count}</dd>
          </div>
          <div>
            <dt>Incorrect delayed responses</dt>
            <dd>{experiment.summary.incorrect_delayed_recall_count}</dd>
          </div>
        </dl>
      </SurfaceCard>

      <SurfaceCard>
        <h2>Planned Versus Actual Retention</h2>
        <dl className="summary-definition-grid">
          <div>
            <dt>Minimum actual retention</dt>
            <dd>
              {formatDuration(experiment.summary.minimum_actual_retention_seconds)}
            </dd>
          </div>
          <div>
            <dt>Maximum actual retention</dt>
            <dd>
              {formatDuration(experiment.summary.maximum_actual_retention_seconds)}
            </dd>
          </div>
          <div>
            <dt>Mean actual retention</dt>
            <dd>{formatDuration(experiment.summary.mean_actual_retention_seconds)}</dd>
          </div>
          <div>
            <dt>Median actual retention</dt>
            <dd>{formatDuration(experiment.summary.median_actual_retention_seconds)}</dd>
          </div>
          <div>
            <dt>Mean lateness</dt>
            <dd>{formatDuration(experiment.summary.mean_lateness_seconds)}</dd>
          </div>
        </dl>
      </SurfaceCard>

      <SurfaceCard>
        <h2>Task Completion</h2>
        <div className="table-scroll">
          <table aria-label={`Task completion records for experiment ${experiment.id}`}>
            <thead>
              <tr>
                <th scope="col">Task</th>
                <th scope="col">Planned Interval</th>
                <th scope="col">Status</th>
                <th scope="col">Assigned</th>
                <th scope="col">Mastered</th>
                <th scope="col">Anchored</th>
                <th scope="col">Learning Attempts</th>
                <th scope="col">Delayed Responses</th>
                <th scope="col">Correct</th>
                <th scope="col">Accuracy</th>
                <th scope="col">Representative Actual Retention</th>
                <th scope="col">Mean Lateness</th>
                <th scope="col">Completed</th>
              </tr>
            </thead>
            <tbody>
              {experiment.tasks.map((task) => (
                <TaskRow key={task.id} task={task} />
              ))}
            </tbody>
          </table>
        </div>
      </SurfaceCard>

      {experiment.curve ? (
        <>
          <SurfaceCard>
            <div className="split-row">
              <div>
                <p className="eyebrow">Official curve</p>
                <h2>Personal Curve V{experiment.curve.version}</h2>
                <p className="formula">{experiment.curve.formula}</p>
              </div>
              <StatusBadge tone={experiment.curve.converged ? "success" : "warning"}>
                {experiment.curve.converged ? "Converged" : "Not converged"}
              </StatusBadge>
            </div>
            <dl className="summary-definition-grid">
              <div>
                <dt>b</dt>
                <dd>
                  {formatNumber(experiment.curve.initial_retention_b)}{" "}
                  {experiment.curve.initial_retention_is_fixed ? "fixed" : "estimated"}
                </dd>
              </div>
              <div>
                <dt>T</dt>
                <dd>
                  {formatNumber(experiment.curve.time_scale_T_seconds)} seconds (
                  {formatDuration(experiment.curve.time_scale_T_seconds)})
                </dd>
              </div>
              <div>
                <dt>c</dt>
                <dd>{formatNumber(experiment.curve.shape_c)}</dd>
              </div>
              <div>
                <dt>Valid observations</dt>
                <dd>{experiment.curve.valid_observation_count}</dd>
              </div>
              <div>
                <dt>Completed time points</dt>
                <dd>{experiment.curve.completed_time_point_count}</dd>
              </div>
              <div>
                <dt>Distinct intervals</dt>
                <dd>{experiment.curve.distinct_planned_interval_count}</dd>
              </div>
              <div>
                <dt>Negative log likelihood</dt>
                <dd>{formatNumber(experiment.curve.negative_log_likelihood)}</dd>
              </div>
              <div>
                <dt>Optimizer</dt>
                <dd>{experiment.curve.optimizer_name}</dd>
              </div>
              <div>
                <dt>Fitted</dt>
                <dd>{formatDateTime(experiment.curve.fitted_at)}</dd>
              </div>
            </dl>
          </SurfaceCard>

          <SurfaceCard>
            <h2>Observed Versus Predicted</h2>
            <CurveVisualization curve={experiment.curve} />
            <div className="table-scroll">
              <table
                aria-label={`Observed time points for curve version ${experiment.curve.version}`}
              >
                <thead>
                  <tr>
                    <th scope="col">Time point</th>
                    <th scope="col">Planned interval</th>
                    <th scope="col">Representative actual</th>
                    <th scope="col">Actual range</th>
                    <th scope="col">Correct count</th>
                    <th scope="col">Total count</th>
                    <th scope="col">Observed retention rate</th>
                    <th scope="col">Predicted retention rate</th>
                  </tr>
                </thead>
                <tbody>
                  {experiment.curve.observed_points.map((point) => (
                    <tr key={point.id}>
                      <td>{point.point_order}</td>
                      <td>{formatDuration(point.planned_interval_seconds)}</td>
                      <td>
                        {formatDuration(
                          point.representative_actual_retention_seconds,
                        )}
                      </td>
                      <td>
                        {formatDuration(point.minimum_actual_retention_seconds)} -{" "}
                        {formatDuration(point.maximum_actual_retention_seconds)}
                      </td>
                      <td>{point.correct_count}</td>
                      <td>{point.total_count}</td>
                      <td>{formatRate(point.observed_retention_rate)}</td>
                      <td>{formatRate(point.predicted_retention_rate)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </SurfaceCard>
        </>
      ) : (
        <SurfaceCard>
          <InlineNotice title="No official curve" tone="warning">
            {experiment.eligibility
              ? `${experiment.eligibility.completed_time_point_count} / ${experiment.eligibility.required_time_point_count} completed time points, ${experiment.eligibility.valid_observation_count} valid observations.`
              : "No curve is associated with this experiment."}
          </InlineNotice>
          {experiment.eligibility ? (
            <ul className="reason-list" aria-label="Curve eligibility reasons">
              {experiment.eligibility.reasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
          ) : null}
        </SurfaceCard>
      )}
    </PageContainer>
  );
}

function TaskRow({ task }: { task: ResearchTaskSummary }) {
  return (
    <tr>
      <td>Task {task.task_order}</td>
      <td>{formatDuration(task.interval_seconds)}</td>
      <td>
        <StatusBadge tone={task.status === "completed" ? "success" : "warning"}>
          {task.status}
        </StatusBadge>
      </td>
      <td>{task.assigned_item_count}</td>
      <td>{task.mastered_item_count}</td>
      <td>{task.anchored_item_count}</td>
      <td>{task.learning_attempt_count}</td>
      <td>{task.delayed_recall_attempt_count}</td>
      <td>{task.correct_delayed_recall_count}</td>
      <td>{formatRateOrUnavailable(task.accuracy)}</td>
      <td>{formatDuration(task.median_actual_retention_seconds)}</td>
      <td>{formatDuration(task.mean_lateness_seconds)}</td>
      <td>{formatDateTime(task.completed_at)}</td>
    </tr>
  );
}

function ExperimentNotFound() {
  return (
    <PageContainer>
      <SurfaceCard>
        <EmptyState
          title="Experiment not found"
          description="No real research experiment exists for that internal ID."
        />
        <div className="form-actions">
          <Link className="button secondary link-button" href="/research/participants">
            Back to Research Participants
          </Link>
        </div>
      </SurfaceCard>
    </PageContainer>
  );
}

function formatDateTime(value: string | null): string {
  if (!value) {
    return "Not recorded";
  }
  return new Intl.DateTimeFormat("en", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function formatDuration(seconds: number | null): string {
  if (seconds === null) {
    return "Not recorded";
  }
  if (seconds < 60) {
    return `${formatNumber(seconds)} ${seconds === 1 ? "second" : "seconds"}`;
  }
  if (seconds < 3600) {
    const minutes = seconds / 60;
    return `${formatNumber(minutes)} ${minutes === 1 ? "minute" : "minutes"}`;
  }
  if (seconds < 86400) {
    const hours = seconds / 3600;
    return `${formatNumber(hours)} ${hours === 1 ? "hour" : "hours"}`;
  }
  const days = seconds / 86400;
  return `${formatNumber(days)} ${days === 1 ? "day" : "days"}`;
}

function formatRate(value: number): string {
  return `${Math.round(value * 100)}%`;
}

function formatRateOrUnavailable(value: number | null): string {
  return value === null ? "Not available" : formatRate(value);
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat("en", {
    maximumFractionDigits: 3,
  }).format(value);
}

function isNotFound(error: unknown): boolean {
  return (
    typeof error === "object" &&
    error !== null &&
    "status" in error &&
    error.status === 404
  );
}
