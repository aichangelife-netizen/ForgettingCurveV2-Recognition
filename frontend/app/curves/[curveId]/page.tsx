"use client";

import { useParams, useRouter } from "next/navigation";
import React, { useEffect, useMemo, useState } from "react";
import { SelectInput, TextInput } from "@/components/ui/Inputs";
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
import { formatJapanDateTime } from "@/lib/time";

type XAxisTickUnit =
  | "minutes"
  | "hours"
  | "days";

const X_AXIS_UNIT_SECONDS: Record<
  XAxisTickUnit,
  number
> = {
  minutes: 60,
  hours: 3600,
  days: 86400,
};

const MAX_X_AXIS_TICKS = 200;

export default function CurveDetailPage() {
  const router = useRouter();
  const params = useParams<{ curveId: string }>();
  const curveId = Number(params.curveId);
  const sessionState = useParticipantSession();
  const session = sessionState.session;
  const [curve, setCurve] = useState<CurveModel | null>(null);
  const [history, setHistory] = useState<CurveModel[]>([]);
  const [loadState, setLoadState] = useState<"loading" | "success" | "error" | "mismatch">("loading");
  const [xAxisTickValue, setXAxisTickValue] =
  useState("1");

  const [xAxisTickUnit, setXAxisTickUnit] =
    useState<XAxisTickUnit>("hours");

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
 
  const parsedXAxisTickValue =
    Number(xAxisTickValue);

  const xAxisValueError =
    !Number.isFinite(parsedXAxisTickValue) ||
    parsedXAxisTickValue <= 0
      ? "Enter a positive interval."
      : "";

  const xAxisTickSeconds =
    xAxisValueError
      ? 3600
      : parsedXAxisTickValue *
        X_AXIS_UNIT_SECONDS[xAxisTickUnit];

  const maxObservedRetentionSeconds =
    points.length > 0
      ? Math.max(
          ...points.map(
            (point) =>
              point.maximum_actual_retention_seconds,
          ),
        )
      : 0;

  const requiredXAxisTickCount =
    maxObservedRetentionSeconds > 0
      ? Math.ceil(
          maxObservedRetentionSeconds /
            xAxisTickSeconds,
        ) + 1
      : 0;

  const xAxisRangeError =
    !xAxisValueError &&
    requiredXAxisTickCount >
      MAX_X_AXIS_TICKS
      ? `This interval would create ${requiredXAxisTickCount} tick marks. Choose a larger interval.`
      : "";

  const xAxisError =
    xAxisValueError || xAxisRangeError;

 

 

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
              Retention time uses a configurable linear x-axis.
              Markers are aggregate observed points; the line is the
              fitted exponential-power curve.
            </p>
          </div>
          <StatusBadge tone={curve.converged ? "success" : "warning"}>
            {curve.converged ? "Converged" : "Not converged"}
          </StatusBadge>
   
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns:
              "minmax(180px, 260px) minmax(180px, 260px)",
            gap: "16px",
            alignItems: "end",
            marginBottom: "20px",
          }}
        >
          <TextInput
            id="curve-x-axis-tick-value"
            label="X-axis tick interval"
            value={xAxisTickValue}
            onChange={setXAxisTickValue}
            inputMode="decimal"
            error={xAxisError || undefined}
            helpText="Sets the time difference between neighboring x-axis tick marks."
          />

          <SelectInput
            id="curve-x-axis-tick-unit"
            label="Unit"
            value={xAxisTickUnit}
            onChange={(value) =>
              setXAxisTickUnit(
                value as XAxisTickUnit,
              )
            }
          >
            <option value="minutes">
              Minutes
            </option>

            <option value="hours">
              Hours
            </option>

            <option value="days">
              Days
            </option>
          </SelectInput>
        </div>
      {xAxisError ? null : (
        <CurveSvg
          curve={curve}
          points={points}
          tickSeconds={xAxisTickSeconds}
          tickValue={parsedXAxisTickValue}
          tickUnit={xAxisTickUnit}
        />
      )}
        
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
            <dd>{formatJapanDateTime(curve.fitted_at)}</dd>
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
                 <td>{formatJapanDateTime(version.fitted_at)}</td>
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
  tickSeconds,
  tickValue,
  tickUnit,
}: {
  curve: CurveModel;
  points: CurveObservedPoint[];
  tickSeconds: number;
  tickValue: number;
  tickUnit: XAxisTickUnit;
}) {
  const height = 320;

  const margin = {
    top: 24,
    right: 24,
    bottom: 58,
    left: 58,
  };

  if (points.length === 0) {
    return (
      <div className="curve-chart">
        No observed points available.
      </div>
    );
  }

  // Largest actual retention time in the observed data.
  const maxTime = Math.max(
    ...points.map(
      (point) =>
        point.maximum_actual_retention_seconds,
    ),
  );

  // Number of user-selected tick intervals needed.
  //
  // Example:
  // maxTime = 13 hours
  // tickSeconds = 5 hours
  //
  // maxUnits = ceil(13 / 5) = 3
  //
  // X axis becomes:
  // 0h, 5h, 10h, 15h
  const maxUnits = Math.max(
    1,
    Math.ceil(maxTime / tickSeconds),
  );

  const maxDisplaySeconds =
    maxUnits * tickSeconds;

  // Give every tick enough visual space.
  // If there are many ticks, the graph becomes wider
  // and the container can scroll horizontally.
  const pixelsPerTick = 64;
  const minimumPlotWidth = 638;

  const plotWidth = Math.max(
    minimumPlotWidth,
    maxUnits * pixelsPerTick,
  );

  const width =
    margin.left +
    plotWidth +
    margin.right;

  const plotHeight =
    height -
    margin.top -
    margin.bottom;

  // Linear X axis.
  const xScale = (seconds: number) => {
    const safeSeconds = Math.max(
      0,
      Math.min(
        seconds,
        maxDisplaySeconds,
      ),
    );

    return (
      margin.left +
      (safeSeconds / maxDisplaySeconds) *
        plotWidth
    );
  };

  const yScale = (rate: number) =>
    margin.top +
    (1 - rate) * plotHeight;

  // One tick for each selected interval.
  const xTicks = Array.from(
    { length: maxUnits + 1 },
    (_, index) => index,
  );

  // Smooth fitted curve.
  const sampleCount = Math.max(
    160,
    Math.min(
      400,
      maxUnits * 6,
    ),
  );

  const pathPoints = Array.from(
    { length: sampleCount },
    (_, index) => {
      const ratio =
        sampleCount === 1
          ? 0
          : index /
            (sampleCount - 1);

      const seconds =
        ratio * maxDisplaySeconds;

      const predicted = Math.exp(
        -Math.pow(
          seconds /
            curve.time_scale_T_seconds,
          curve.shape_c,
        ),
      );

      return `${xScale(seconds)},${yScale(predicted)}`;
    },
  );

  return (
    <div
      className="curve-chart"
      role="img"
      aria-label="Fitted curve with observed aggregate markers"
    >
      <div
        style={{
          overflowX: "auto",
          overflowY: "hidden",
        }}
      >
        <svg
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          aria-hidden="true"
        >
          {/* Y axis */}
          <line
            x1={margin.left}
            y1={margin.top}
            x2={margin.left}
            y2={height - margin.bottom}
            className="chart-axis"
          />

          {/* X axis */}
          <line
            x1={margin.left}
            y1={height - margin.bottom}
            x2={width - margin.right}
            y2={height - margin.bottom}
            className="chart-axis"
          />

          {/* Y-axis grid and labels */}
          {[0, 0.25, 0.5, 0.75, 1].map(
            (tick) => (
              <g key={tick}>
                <line
                  x1={margin.left}
                  x2={width - margin.right}
                  y1={yScale(tick)}
                  y2={yScale(tick)}
                  className="chart-grid"
                />

                <text
                  x={margin.left - 10}
                  y={yScale(tick) + 4}
                  textAnchor="end"
                  className="chart-label"
                >
                  {tick.toFixed(2)}
                </text>
              </g>
            ),
          )}

          {/* X-axis ticks */}
          {xTicks.map((unitIndex) => {
            const seconds =
              unitIndex * tickSeconds;

            return (
              <g key={unitIndex}>
                <line
                  x1={xScale(seconds)}
                  x2={xScale(seconds)}
                  y1={height - margin.bottom}
                  y2={
                    height -
                    margin.bottom +
                    6
                  }
                  className="chart-axis"
                />

                <text
                  x={xScale(seconds)}
                  y={
                    height -
                    margin.bottom +
                    22
                  }
                  textAnchor="middle"
                  className="chart-label"
                >
                  {formatXAxisTick(
                    seconds,
                    tickUnit,
                  )}
                </text>
              </g>
            );
          })}

          {/* Fitted curve */}
          <polyline
            points={pathPoints.join(" ")}
            className="chart-line"
            fill="none"
          />

          {/* Observed and predicted points */}
          {points.map((point) => (
            <g key={point.id}>
              <circle
                cx={xScale(
                  point.representative_actual_retention_seconds,
                )}
                cy={yScale(
                  point.observed_retention_rate,
                )}
                r="5"
                className="chart-marker observed"
              />

              <rect
                x={
                  xScale(
                    point.representative_actual_retention_seconds,
                  ) - 4
                }
                y={
                  yScale(
                    point.predicted_retention_rate,
                  ) - 4
                }
                width="8"
                height="8"
                className="chart-marker predicted"
              />
            </g>
          ))}

          {/* X-axis title */}
          <text
            x={width / 2}
            y={height - 8}
            textAnchor="middle"
            className="chart-label"
          >
            Retention time
            {" — tick interval: "}
            {formatXAxisInterval(
              tickValue,
              tickUnit,
            )}
          </text>

          {/* Y-axis title */}
          <text
            x="18"
            y={height / 2}
            transform={`rotate(-90 18 ${height / 2})`}
            textAnchor="middle"
            className="chart-label"
          >
            Recognition accuracy
          </text>
        </svg>
      </div>

      <div
        className="chart-legend"
        aria-label="Curve legend"
      >
        <span>
          <span className="legend-line" />{" "}
          Fitted curve
        </span>

        <span>
          <span className="legend-dot" />{" "}
          Observed aggregate
        </span>

        <span>
          <span className="legend-square" />{" "}
          Predicted at point
        </span>
      </div>
    </div>
  );
}

function formatXAxisTick(
  seconds: number,
  unit: XAxisTickUnit,
): string {
  if (unit === "minutes") {
    return `${formatNumber(
      seconds / 60,
    )}m`;
  }

  if (unit === "hours") {
    return `${formatNumber(
      seconds / 3600,
    )}h`;
  }

  return `${formatNumber(
    seconds / 86400,
  )}d`;
}

function formatXAxisInterval(
  value: number,
  unit: XAxisTickUnit,
): string {
  const singular =
    value === 1;

  if (unit === "minutes") {
    return `${formatNumber(value)} ${
      singular ? "minute" : "minutes"
    }`;
  }

  if (unit === "hours") {
    return `${formatNumber(value)} ${
      singular ? "hour" : "hours"
    }`;
  }

  return `${formatNumber(value)} ${
    singular ? "day" : "days"
  }`;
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



function formatNumber(value: number): string {
  return new Intl.NumberFormat("en", {
    maximumFractionDigits: 3,
  }).format(value);
}

function formatPercent(value: number): string {
  return `${Math.round(value * 100)}%`;
}
