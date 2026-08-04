import Link from "next/link";
import React from "react";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { EmptyState, ErrorState } from "@/components/ui/States";
import {
  getResearchParticipant,
  type ResearchCurveSummary,
  type ResearchParticipantDetail,
} from "@/lib/api/research";

type PageProps = {
  params: Promise<{
    participantId: string;
  }>;
};

export default async function ParticipantDetailPage({ params }: PageProps) {
  const { participantId } = await params;
  const numericParticipantId = Number(participantId);

  if (!Number.isInteger(numericParticipantId) || numericParticipantId <= 0) {
    return <ParticipantNotFound />;
  }

  let data: ResearchParticipantDetail;
  try {
    data = await getResearchParticipant(numericParticipantId);
  } catch (error) {
    if (isNotFound(error)) {
      return <ParticipantNotFound />;
    }
    return (
      <PageContainer>
        <ErrorState message="Research participant data could not be loaded." />
      </PageContainer>
    );
  }

  const groupedCurves = groupCurvesByLanguagePair(data.curves);

  return (
    <PageContainer size="wide">
      <Link className="text-link" href="/research/participants">
        Back to Research Participants
      </Link>
      <SectionHeader
        eyebrow="Research participant"
        title={data.participant.display_name}
        description={`Participant Code ${data.participant.participant_code}`}
      />

      <SurfaceCard>
        <dl className="summary-definition-grid">
          <div>
            <dt>Internal ID</dt>
            <dd>{data.participant.id}</dd>
          </div>
          <div>
            <dt>Created</dt>
            <dd>{formatDateTime(data.participant.created_at)}</dd>
          </div>
          <div>
            <dt>Total experiments</dt>
            <dd>{data.summary.experiment_count}</dd>
          </div>
          <div>
            <dt>Completed experiments</dt>
            <dd>{data.summary.completed_experiment_count}</dd>
          </div>
          <div>
            <dt>Task completion</dt>
            <dd>
              {data.summary.completed_task_count} / {data.summary.total_task_count}
            </dd>
          </div>
          <div>
            <dt>Learning attempts</dt>
            <dd>{data.summary.learning_attempt_count}</dd>
          </div>
          <div>
            <dt>Delayed responses</dt>
            <dd>{data.summary.delayed_recall_attempt_count}</dd>
          </div>
          <div>
            <dt>Valid observations</dt>
            <dd>{data.summary.valid_delayed_observation_count}</dd>
          </div>
          <div>
            <dt>Language pairs</dt>
            <dd>{formatLanguagePairs(data.summary.language_pairs)}</dd>
          </div>
          <div>
            <dt>Official curve count</dt>
            <dd>{data.summary.curve_count}</dd>
          </div>
          <div>
            <dt>Latest participant status</dt>
            <dd>{data.summary.latest_status ?? "No experiments"}</dd>
          </div>
        </dl>
      </SurfaceCard>

      <SurfaceCard>
        <h2>Experiments</h2>
        {data.experiments.length === 0 ? (
          <EmptyState
            title="No experiments"
            description="This participant has no real experiments yet."
          />
        ) : (
          <div className="table-scroll">
            <table aria-label={`Experiments for ${data.participant.display_name}`}>
              <thead>
                <tr>
                  <th scope="col">Experiment ID</th>
                  <th scope="col">Language Pair</th>
                  <th scope="col">Created</th>
                  <th scope="col">Task Progress</th>
                  <th scope="col">Status</th>
                  <th scope="col">Learning Attempts</th>
                  <th scope="col">Delayed Responses</th>
                  <th scope="col">Accuracy</th>
                  <th scope="col">Latest Curve</th>
                </tr>
              </thead>
              <tbody>
                {data.experiments.map((experiment) => (
                  <tr key={experiment.id}>
                    <td>
                      <Link href={`/research/experiments/${experiment.id}`}>
                        {experiment.id}
                      </Link>
                    </td>
                    <td>{experiment.language_pair.display_name}</td>
                    <td>{formatDateTime(experiment.created_at)}</td>
                    <td>
                      {experiment.completed_task_count} / {experiment.task_count}
                    </td>
                    <td>
                      <StatusBadge
                        tone={
                          experiment.status === "completed" ? "success" : "warning"
                        }
                      >
                        {experiment.status}
                      </StatusBadge>
                    </td>
                    <td>{experiment.learning_attempt_count}</td>
                    <td>{experiment.delayed_recall_attempt_count}</td>
                    <td>{formatRateOrUnavailable(experiment.delayed_recall_accuracy)}</td>
                    <td>
                      {experiment.latest_curve_id
                        ? `V${experiment.latest_curve_version}`
                        : "No official curve"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SurfaceCard>

      {groupedCurves.map((group) => (
        <SurfaceCard key={group.languagePairId}>
          <div className="detail-header">
            <div>
              <p className="eyebrow">Curve versions</p>
              <h2>{group.displayName}</h2>
            </div>
            <StatusBadge tone="success">{group.curves.length} versions</StatusBadge>
          </div>
          <div className="table-scroll">
            <table aria-label={`${group.displayName} research curve versions`}>
              <thead>
                <tr>
                  <th>Curve</th>
                  <th>Trigger experiment</th>
                  <th>T</th>
                  <th>c</th>
                  <th>Observations</th>
                  <th>Time points</th>
                  <th>Fitted</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {group.curves.map((curve) => (
                  <tr key={curve.id}>
                    <td>Personal Curve V{curve.version}</td>
                    <td>
                      <Link href={`/research/experiments/${curve.trigger_experiment_id}`}>
                        {curve.trigger_experiment_id}
                      </Link>
                    </td>
                    <td>{formatDuration(curve.time_scale_T_seconds)}</td>
                    <td>{formatNumber(curve.shape_c)}</td>
                    <td>{curve.valid_observation_count}</td>
                    <td>{curve.completed_time_point_count}</td>
                    <td>{formatDateTime(curve.fitted_at)}</td>
                    <td>
                      <Link
                        className="text-link"
                        href={`/research/experiments/${curve.trigger_experiment_id}`}
                      >
                        View Curve
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </SurfaceCard>
      ))}
    </PageContainer>
  );
}

function ParticipantNotFound() {
  return (
    <PageContainer>
      <SurfaceCard>
        <EmptyState
          title="Participant not found"
          description="No real research participant exists for that internal ID."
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

function groupCurvesByLanguagePair(curves: ResearchCurveSummary[]) {
  const groups = new Map<
    number,
    { languagePairId: number; displayName: string; curves: ResearchCurveSummary[] }
  >();
  for (const curve of curves) {
    const group = groups.get(curve.language_pair.id) ?? {
      languagePairId: curve.language_pair.id,
      displayName: curve.language_pair.display_name,
      curves: [],
    };
    group.curves.push(curve);
    groups.set(curve.language_pair.id, group);
  }
  return Array.from(groups.values()).map((group) => ({
    ...group,
    curves: group.curves.sort((first, second) => second.version - first.version),
  }));
}

function formatLanguagePairs(
  pairs: ResearchParticipantDetail["summary"]["language_pairs"],
): string {
  if (pairs.length === 0) {
    return "None";
  }
  return pairs.map((pair) => pair.display_name).join(", ");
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

function formatDuration(seconds: number): string {
  if (seconds < 60) {
    return `${formatNumber(seconds)} seconds`;
  }
  if (seconds < 3600) {
    return `${formatNumber(seconds / 60)} minutes`;
  }
  if (seconds < 86400) {
    return `${formatNumber(seconds / 3600)} hours`;
  }
  return `${formatNumber(seconds / 86400)} days`;
}

function formatRateOrUnavailable(value: number | null): string {
  return value === null ? "Not available" : `${Math.round(value * 100)}%`;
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
