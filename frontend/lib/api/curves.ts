import { backendApiUrl } from "./health";
import type { LanguagePair } from "./languages";

export type CurveObservedPoint = {
  id: number;
  point_order: number;
  planned_interval_seconds: number;
  representative_actual_retention_seconds: number;
  minimum_actual_retention_seconds: number;
  maximum_actual_retention_seconds: number;
  correct_count: number;
  total_count: number;
  observed_retention_rate: number;
  predicted_retention_rate: number;
};

export type CurveModel = {
  id: number;
  participant: {
    id: number;
    participant_code: string;
    display_name: string;
  };
  language_pair: LanguagePair;
  trigger_experiment: {
    id: number;
    completed_at: string | null;
    status: string;
  };
  version: number;
  model_name: string;
  formula: string;
  initial_retention_b: number;
  initial_retention_is_fixed: boolean;
  time_scale_T_seconds: number;
  shape_c: number;
  valid_observation_count: number;
  completed_time_point_count: number;
  distinct_planned_interval_count: number;
  negative_log_likelihood: number;
  converged: boolean;
  optimizer_name: string;
  fitted_at: string;
  observed_points: CurveObservedPoint[];
};

export type CurveEligibility = {
  eligible: boolean;
  completed_time_point_count: number;
  required_time_point_count: number;
  distinct_interval_count: number;
  valid_observation_count: number;
  correct_observation_count: number;
  incorrect_observation_count: number;
  reasons: string[];
  existing_curve_id: number | null;
};

export async function listCurves(
  participantId: number,
  languagePairId?: number,
): Promise<CurveModel[]> {
  const query = languagePairId ? `?language_pair_id=${languagePairId}` : "";
  return getJson<CurveModel[]>(`/api/participants/${participantId}/curves${query}`);
}

export async function getLatestCurve(
  participantId: number,
  languagePairId: number,
): Promise<CurveModel> {
  return getJson<CurveModel>(
    `/api/participants/${participantId}/curves/latest?language_pair_id=${languagePairId}`,
  );
}

export async function getCurve(
  participantId: number,
  curveId: number,
): Promise<CurveModel> {
  return getJson<CurveModel>(`/api/participants/${participantId}/curves/${curveId}`);
}

export async function getCurveEligibility(
  participantId: number,
  experimentId: number,
): Promise<CurveEligibility> {
  return getJson<CurveEligibility>(
    `/api/participants/${participantId}/experiments/${experimentId}/curve-eligibility`,
  );
}

export async function fitCurveForExperiment(
  participantId: number,
  experimentId: number,
): Promise<CurveModel> {
  return sendJson<CurveModel>(
    `/api/participants/${participantId}/experiments/${experimentId}/curve-fit`,
    "POST",
  );
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${backendApiUrl()}${path}`, {
    headers: {
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return parseResponse<T>(response);
}

async function sendJson<T>(path: string, method: "POST"): Promise<T> {
  const response = await fetch(`${backendApiUrl()}${path}`, {
    method,
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
  });
  return parseResponse<T>(response);
}

async function parseResponse<T>(response: Response): Promise<T> {
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const code = data?.error?.code ?? "request_failed";
    const message =
      data?.error?.message ?? `Request failed with status ${response.status}`;
    throw new CurveApiError(code, message, response.status);
  }
  return data as T;
}

export class CurveApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}
