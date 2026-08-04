import React from "react";
import { formatDuration, formatRate } from "@/lib/demo/format";

const chartWidth = 720;
const chartHeight = 320;
const margin = { top: 24, right: 24, bottom: 58, left: 58 };

type CurveVisualizationPoint = {
  id?: number;
  point_order?: number;
  retention_seconds?: number;
  representative_actual_retention_seconds?: number;
  observed_retention_rate: number;
};

type CurveVisualizationModel = {
  id: number | string;
  language_pair:
    | string
    | {
        display_name: string;
        source_language?: { display_name: string };
        target_language?: { display_name: string };
      };
  time_scale_T_seconds: number;
  shape_c: number;
  observed_points: CurveVisualizationPoint[];
};

export function CurveVisualization({ curve }: { curve: CurveVisualizationModel }) {
  const points = curve.observed_points;
  const pointSeconds = points
    .map(pointRetentionSeconds)
    .filter((seconds) => Number.isFinite(seconds) && seconds > 0);
  if (points.length === 0 || pointSeconds.length === 0) {
    return (
      <figure className="curve-figure">
        <div className="state-panel loading-state" role="status">
          No observed points available.
        </div>
      </figure>
    );
  }
  const maxSeconds = Math.max(...pointSeconds);
  const minSeconds = Math.min(...pointSeconds);
  const plotWidth = chartWidth - margin.left - margin.right;
  const plotHeight = chartHeight - margin.top - margin.bottom;

  function x(seconds: number) {
    const logMin = Math.log10(minSeconds);
    const logMax = Math.log10(maxSeconds);
    const ratio =
      logMax === logMin ? 0.5 : (Math.log10(seconds) - logMin) / (logMax - logMin);
    return finiteCoordinate(margin.left + ratio * plotWidth, margin.left);
  }

  function y(probability: number) {
    return finiteCoordinate(margin.top + (1 - probability) * plotHeight, margin.top);
  }

  function predicted(seconds: number) {
    return Math.exp(-Math.pow(seconds / curve.time_scale_T_seconds, curve.shape_c));
  }

  const samples = Array.from({ length: 80 }, (_, index) => {
    const ratio = index / 79;
    const seconds =
      minSeconds === maxSeconds
        ? minSeconds
        : minSeconds *
          Math.pow(maxSeconds / minSeconds, Number.isFinite(ratio) ? ratio : 0);
    return `${x(seconds)},${y(predicted(seconds))}`;
  }).join(" ");

  const languagePair =
    typeof curve.language_pair === "string"
      ? curve.language_pair
      : curve.language_pair.source_language && curve.language_pair.target_language
        ? `${curve.language_pair.source_language.display_name} → ${curve.language_pair.target_language.display_name}`
        : curve.language_pair.display_name;
  const description = `Fitted normalized forgetting curve for ${languagePair}. Observed points range from ${formatDuration(
    minSeconds,
  )} to ${formatDuration(maxSeconds)} with y-axis retention probability from 0 to 1.`;

  return (
    <figure className="curve-figure">
      <svg
        aria-labelledby={`curve-title-${curve.id} curve-desc-${curve.id}`}
        className="curve-chart"
        role="img"
        viewBox={`0 0 ${chartWidth} ${chartHeight}`}
      >
        <title id={`curve-title-${curve.id}`}>Personal forgetting curve</title>
        <desc id={`curve-desc-${curve.id}`}>{description}</desc>
        <line
          className="axis-line"
          x1={margin.left}
          x2={margin.left}
          y1={margin.top}
          y2={chartHeight - margin.bottom}
        />
        <line
          className="axis-line"
          x1={margin.left}
          x2={chartWidth - margin.right}
          y1={chartHeight - margin.bottom}
          y2={chartHeight - margin.bottom}
        />
        {[0, 0.25, 0.5, 0.75, 1].map((tick) => (
          <g key={tick}>
            <line
              className="grid-line"
              x1={margin.left}
              x2={chartWidth - margin.right}
              y1={y(tick)}
              y2={y(tick)}
            />
            <text className="axis-label" x={margin.left - 12} y={y(tick) + 4}>
              {tick.toFixed(2)}
            </text>
          </g>
        ))}
        {points.map((point) => (
          <text
            className="axis-label"
            key={pointKey(point)}
            textAnchor="middle"
            x={x(pointRetentionSeconds(point))}
            y={chartHeight - margin.bottom + 24}
          >
            {formatDuration(pointRetentionSeconds(point))}
          </text>
        ))}
        <polyline className="curve-line" points={samples} />
        {points.map((point, index) => (
          <g key={pointKey(point)}>
            <circle
              className="observed-point"
              cx={x(pointRetentionSeconds(point))}
              cy={y(point.observed_retention_rate)}
              r="6"
            />
            <text
              className="point-label"
              textAnchor="middle"
              x={x(pointRetentionSeconds(point))}
              y={y(point.observed_retention_rate) - 12}
            >
              P{index + 1}
            </text>
          </g>
        ))}
        <text
          className="axis-title"
          textAnchor="middle"
          x={margin.left + plotWidth / 2}
          y={chartHeight - 12}
        >
          Retention time
        </text>
        <text
          className="axis-title"
          textAnchor="middle"
          transform={`translate(16 ${margin.top + plotHeight / 2}) rotate(-90)`}
        >
          Retention probability
        </text>
      </svg>
      <figcaption>
        Fitted curve plus labeled observed markers. Observed rates range from{" "}
        {formatRate(Math.min(...points.map((point) => point.observed_retention_rate)))}{" "}
        to {formatRate(Math.max(...points.map((point) => point.observed_retention_rate)))}.
      </figcaption>
    </figure>
  );
}

function finiteCoordinate(value: number, fallback: number): number {
  return Number.isFinite(value) ? value : fallback;
}

function pointRetentionSeconds(point: CurveVisualizationPoint): number {
  const seconds =
    point.retention_seconds ??
    point.representative_actual_retention_seconds ??
    1;
  return Number.isFinite(seconds) && seconds > 0 ? seconds : 1;
}

function pointKey(point: CurveVisualizationPoint): number | string {
  return point.id ?? point.retention_seconds ?? point.point_order ?? pointRetentionSeconds(point);
}
