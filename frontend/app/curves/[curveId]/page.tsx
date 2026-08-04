"use client";

import { useParams, useRouter } from "next/navigation";
import React, { useEffect, useMemo, useState } from "react";
import { PrimaryLinkButton, SecondaryLinkButton } from "@/components/ui/Buttons";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import {
  getCurve,
  listCurves,
  type CurveModel,
  type CurveObservedPoint,
} from "@/lib/api/curves";
import { languagePairDirectionLabel } from "@/lib/api/languages";
import { useParticipantSession } from "@/lib/session/use-participant-session";

export default function CurveDetailPage() {
  const router = useRouter();
  const params = useParams<{ curveId: string }>();
  const curveId = Number(params.curveId);
  const sessionState = useParticipantSession();
  const session = sessionState.session;
  const [curve, setCurve] = useState<CurveModel | null>(null);
  const [history, setHistory] = useState<CurveModel[]>([]);
  const [loadState, setLoadState] = useState<"loading" | "success" | "error" | "mismatch">("loading");

  useEffect(() => {
    if (sessionState.status !== "ready") {
      return;
    }
    if (!sessionState.session) {
      router.replace("/");
      return;
    }
    if (!Number.isInteger(curveId) || curveId <= 0) {
      setLoadState("error");
      return;
    }

    let ignore = false;
    async function loadCurve() {
      try {
        const loadedCurve = await getCurve(sessionState.session!.participantId, curveId);
        if (loadedCurve.participant.id !== sessionState.session!.participantId) {
          setLoadState("mismatch");
          return;
        }
        const versions = await listCurves(
          sessionState.session!.participantId,
          loadedCurve.language_pair.id,
        );
        if (!ignore) {
          setCurve(loadedCurve);
          setHistory(versions);
          setLoadState("success");
        }
      } catch {
        if (!ignore) {
          setLoadState("error");
        }
      }
    }
    void loadCurve();
    return () => {
      ignore = true;
    };
  }, [curveId, router, sessionState]);

  const points = useMemo(() => curve?.observed_points ?? [], [curve]);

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
        <LoadingState label="Loading curve..." />
      </PageContainer>
    );
  }

  if (loadState === "mismatch") {
    return (
      <PageContainer>
        <EmptyState
          title="Curve unavailable"
          description="This browser session cannot open that personal curve."
        />
      </PageContainer>
    );
  }

  if (loadState === "error" || !curve) {
    return (
      <PageContainer>
        <ErrorState message="Personal curve could not be loaded." />
      </PageContainer>
    );
  }

  return (
    <PageContainer size="wide">
      <SectionHeader
        eyebrow="Personal forgetting curve"
        title={`Personal Forgetting Curve V${curve.version}`}
        description={`${curve.participant.display_name}, ${languagePairDirectionLabel(curve.language_pair)}.`}
      />

      <div className="summary-grid" aria-label="Curve summary">
        <SurfaceCard>
          <p className="eyebrow">Formula</p>
          <strong className="summary-word">{curve.formula}</strong>
        </SurfaceCard>
        <SurfaceCard>
          <p className="eyebrow">b</p>
          <strong className="summary-word">1 fixed</strong>
        </SurfaceCard>
        <SurfaceCard>
          <p className="eyebrow">T</p>
          <strong className="summary-word">
            {formatNumber(curve.time_scale_T_seconds)}s
          </strong>
          <span className="table-note">{formatInterval(Math.round(curve.time_scale_T_seconds))}</span>
        </SurfaceCard>
        <SurfaceCard>
          <p className="eyebrow">c</p>
          <strong className="summary-word">{formatNumber(curve.shape_c)}</strong>
        </SurfaceCard>
      </div>

      <SurfaceCard>
        <div className="detail-header">
          <div>
            <h2>Observed Versus Predicted</h2>
            <p className="lede">
              Retention time uses a log-scaled x-axis. Markers are aggregate
              observed points; the line is the fitted exponential-power curve.
            </p>
          </div>
          <StatusBadge tone={curve.converged ? "success" : "warning"}>
            {curve.converged ? "Converged" : "Not converged"}
          </StatusBadge>
        </div>
        <CurveSvg curve={curve} points={points} />
        <dl className="detail-list">
          <div>
            <dt>Observations</dt>
            <dd>{curve.valid_observation_count}</dd>
          </div>
          <div>
            <dt>Completed time points</dt>
            <dd>{curve.completed_time_point_count}</dd>
          </div>
          <div>
            <dt>Negative log likelihood</dt>
            <dd>{formatNumber(curve.negative_log_likelihood)}</dd>
          </div>
          <div>
            <dt>Optimizer</dt>
            <dd>{curve.optimizer_name}</dd>
          </div>
          <div>
            <dt>Fitted</dt>
            <dd>{formatDateTime(curve.fitted_at)}</dd>
          </div>
          <div>
            <dt>Trigger experiment</dt>
            <dd>Experiment {curve.trigger_experiment.id}</dd>
          </div>
        </dl>
      </SurfaceCard>

      <SurfaceCard>
        <h2>Observed Points</h2>
        <div className="table-scroll">
          <table aria-label="Observed aggregate points">
            <thead>
              <tr>
                <th>Time point</th>
                <th>Planned interval</th>
                <th>Representative actual</th>
                <th>Observed</th>
                <th>Predicted</th>
                <th>Correct</th>
              </tr>
            </thead>
            <tbody>
              {points.map((point) => (
                <tr key={point.id}>
                  <td>{point.point_order}</td>
                  <td>{formatInterval(point.planned_interval_seconds)}</td>
                  <td>{formatInterval(point.representative_actual_retention_seconds)}</td>
                  <td>{formatPercent(point.observed_retention_rate)}</td>
                  <td>{formatPercent(point.predicted_retention_rate)}</td>
                  <td>
                    {point.correct_count} / {point.total_count}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SurfaceCard>

      <SurfaceCard>
        <h2>Version History</h2>
        <div className="table-scroll">
          <table aria-label="Curve version history">
            <thead>
              <tr>
                <th>Version</th>
                <th>Language pair</th>
                <th>Trigger</th>
                <th>Fitted</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {history.map((version) => (
                <tr key={version.id}>
                  <td>V{version.version}</td>
                  <td>{languagePairDirectionLabel(version.language_pair)}</td>
                  <td>Experiment {version.trigger_experiment.id}</td>
                  <td>{formatDateTime(version.fitted_at)}</td>
                  <td>
                    <PrimaryLinkButton href={`/curves/${version.id}`}>
                      View Curve
                    </PrimaryLinkButton>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="form-actions">
          <SecondaryLinkButton href="/curves">All Curves</SecondaryLinkButton>
          <SecondaryLinkButton href="/dashboard">Dashboard</SecondaryLinkButton>
        </div>
      </SurfaceCard>
    </PageContainer>
  );
}

function CurveSvg({
  curve,
  points,
}: {
  curve: CurveModel;
  points: CurveObservedPoint[];
}) {
  const width = 720;
  const height = 320;
  const margin = { top: 24, right: 24, bottom: 52, left: 58 };
  const minTime = Math.max(1, Math.min(...points.map((point) => point.minimum_actual_retention_seconds)));
  const maxTime = Math.max(minTime + 1, Math.max(...points.map((point) => point.maximum_actual_retention_seconds)));
  const logMin = Math.log(minTime);
  const logMax = Math.log(maxTime);
  const xScale = (seconds: number) =>
    margin.left +
    ((Math.log(Math.max(seconds, minTime)) - logMin) / (logMax - logMin || 1)) *
      (width - margin.left - margin.right);
  const yScale = (rate: number) =>
    margin.top + (1 - rate) * (height - margin.top - margin.bottom);
  const pathPoints = Array.from({ length: 72 }, (_, index) => {
    const ratio = index / 71;
    const seconds = Math.exp(logMin + ratio * (logMax - logMin));
    const predicted = Math.exp(
      -Math.pow(seconds / curve.time_scale_T_seconds, curve.shape_c),
    );
    return `${xScale(seconds)},${yScale(predicted)}`;
  });

  return (
    <div className="curve-chart" role="img" aria-label="Fitted curve with observed aggregate markers">
      <svg viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
        <line x1={margin.left} y1={margin.top} x2={margin.left} y2={height - margin.bottom} className="chart-axis" />
        <line x1={margin.left} y1={height - margin.bottom} x2={width - margin.right} y2={height - margin.bottom} className="chart-axis" />
        {[0, 0.25, 0.5, 0.75, 1].map((tick) => (
          <g key={tick}>
            <line x1={margin.left} x2={width - margin.right} y1={yScale(tick)} y2={yScale(tick)} className="chart-grid" />
            <text x={margin.left - 10} y={yScale(tick) + 4} textAnchor="end" className="chart-label">
              {tick.toFixed(2)}
            </text>
          </g>
        ))}
        <polyline points={pathPoints.join(" ")} className="chart-line" fill="none" />
        {points.map((point) => (
          <g key={point.id}>
            <circle
              cx={xScale(point.representative_actual_retention_seconds)}
              cy={yScale(point.observed_retention_rate)}
              r="5"
              className="chart-marker observed"
            />
            <rect
              x={xScale(point.representative_actual_retention_seconds) - 4}
              y={yScale(point.predicted_retention_rate) - 4}
              width="8"
              height="8"
              className="chart-marker predicted"
            />
          </g>
        ))}
        <text x={width / 2} y={height - 12} textAnchor="middle" className="chart-label">
          Retention time (log scale)
        </text>
        <text x="18" y={height / 2} transform={`rotate(-90 18 ${height / 2})`} textAnchor="middle" className="chart-label">
          Retention probability
        </text>
      </svg>
      <div className="chart-legend" aria-label="Curve legend">
        <span><span className="legend-line" /> Fitted curve</span>
        <span><span className="legend-dot" /> Observed aggregate</span>
        <span><span className="legend-square" /> Predicted at point</span>
      </div>
    </div>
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

function formatDateTime(value: string): string {
  return new Intl.DateTimeFormat("en", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat("en", {
    maximumFractionDigits: 3,
  }).format(value);
}

function formatPercent(value: number): string {
  return `${Math.round(value * 100)}%`;
}
