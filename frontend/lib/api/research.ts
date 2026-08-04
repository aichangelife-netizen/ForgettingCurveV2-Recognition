import { backendApiUrl } from "./health";
import type { CurveEligibility, CurveModel } from "./curves";
import type { LanguagePair } from "./languages";

export type ResearchParticipantSummary = {
  id: number;
  display_name: string;
  participant_code: string;
  created_at: string;
  experiment_count: number;
  completed_experiment_count: number;
  active_experiment_count: number;
  cancelled_experiment_count: number;
  language_pairs: LanguagePair[];
  latest_experiment_id: number | null;
  latest_experiment_status: string | null;
  latest_experiment_created_at: string | null;
  completed_task_count: number;
  total_task_count: number;
  curve_count: number;
  latest_curve_id: number | null;
  latest_curve_version: number | null;
  latest_curve_fitted_at: string | null;
};

export type ResearchParticipantList = {
  items: ResearchParticipantSummary[];
  page: number;
  page_size: number;
  total_count: number;
};

export type ResearchParticipantIdentity = {
  id: number;
  display_name: string;
  participant_code: string;
  created_at: string;
  updated_at: string;
};

export type ResearchParticipantAggregate = {
  experiment_count: number;
  completed_experiment_count: number;
  active_experiment_count: number;
  cancelled_experiment_count: number;
  total_task_count: number;
  completed_task_count: number;
  learning_attempt_count: number;
  delayed_recall_attempt_count: number;
  valid_delayed_observation_count: number;
  curve_count: number;
  language_pairs: LanguagePair[];
  latest_status: string | null;
};

export type ResearchCurveSummary = {
  id: number;
  language_pair: LanguagePair;
  version: number;
  trigger_experiment_id: number;
  initial_retention_b: number;
  initial_retention_is_fixed: boolean;
  time_scale_T_seconds: number;
  shape_c: number;
  valid_observation_count: number;
  completed_time_point_count: number;
  negative_log_likelihood: number;
  converged: boolean;
  fitted_at: string;
};

export type ResearchExperimentSummary = {
  id: number;
  language_pair: LanguagePair;
  status: string;
  task_count: number;
  items_per_task: number;
  completed_task_count: number;
  active_or_pending_task_count: number;
  required_vocabulary_count: number;
  learning_attempt_count: number;
  delayed_recall_attempt_count: number;
  valid_observation_count: number;
  correct_delayed_recall_count: number;
  delayed_recall_accuracy: number | null;
  created_at: string;
  activated_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  latest_curve_id: number | null;
  latest_curve_version: number | null;
};

export type ResearchParticipantDetail = {
  participant: ResearchParticipantIdentity;
  summary: ResearchParticipantAggregate;
  experiments: ResearchExperimentSummary[];
  curves: ResearchCurveSummary[];
};

export type ResearchParticipantCurves = {
  participant: ResearchParticipantIdentity;
  curves: ResearchCurveSummary[];
};

export type ResearchStats = {
  minimum_actual_retention_seconds: number | null;
  maximum_actual_retention_seconds: number | null;
  mean_actual_retention_seconds: number | null;
  median_actual_retention_seconds: number | null;
  mean_lateness_seconds: number | null;
};

export type ResearchExperimentAggregate = ResearchStats & {
  completed_task_count: number;
  learning_attempt_count: number;
  delayed_recall_attempt_count: number;
  valid_observation_count: number;
  excluded_observation_count: number;
  correct_delayed_recall_count: number;
  incorrect_delayed_recall_count: number;
  delayed_recall_accuracy: number | null;
};

export type ResearchTaskSummary = ResearchStats & {
  id: number;
  task_order: number;
  interval_seconds: number;
  status: string;
  assigned_item_count: number;
  mastered_item_count: number;
  anchored_item_count: number;
  learning_attempt_count: number;
  delayed_recall_attempt_count: number;
  correct_delayed_recall_count: number;
  incorrect_delayed_recall_count: number;
  accuracy: number | null;
  started_at: string | null;
  mastery_check_started_at: string | null;
  activation_review_started_at: string | null;
  activated_at: string | null;
  due_at: string | null;
  testing_started_at: string | null;
  completed_at: string | null;
  earliest_anchor_at: string | null;
  latest_anchor_at: string | null;
  earliest_scheduled_at: string | null;
  latest_scheduled_at: string | null;
  valid_observation_count: number;
  excluded_observation_count: number;
};

export type ResearchExperiment = {
  id: number;
  participant: {
    id: number;
    display_name: string;
    participant_code: string;
  };
  language_pair: LanguagePair;
  status: string;
  task_count: number;
  items_per_task: number;
  required_vocabulary_count: number;
  random_seed: number;
  assignment_frozen_at: string | null;
  created_at: string;
  activated_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  summary: ResearchExperimentAggregate;
  tasks: ResearchTaskSummary[];
  curve: CurveModel | null;
  eligibility: CurveEligibility | null;
};

export async function listResearchParticipants(params: {
  search?: string;
  page?: number;
  page_size?: number;
  latest_status?: string;
  language_pair_id?: number;
} = {}): Promise<ResearchParticipantList> {
  const query = new URLSearchParams({
    page: String(params.page ?? 1),
    page_size: String(params.page_size ?? 25),
  });
  if (params.search?.trim()) {
    query.set("search", params.search.trim());
  }
  if (params.latest_status) {
    query.set("latest_status", params.latest_status);
  }
  if (params.language_pair_id) {
    query.set("language_pair_id", String(params.language_pair_id));
  }
  return getJson<ResearchParticipantList>(`/api/research/participants?${query}`);
}

export async function getResearchParticipant(
  participantId: number,
): Promise<ResearchParticipantDetail> {
  return getJson<ResearchParticipantDetail>(
    `/api/research/participants/${participantId}`,
  );
}

export async function getResearchExperiment(
  experimentId: number,
): Promise<ResearchExperiment> {
  return getJson<ResearchExperiment>(`/api/research/experiments/${experimentId}`);
}

export async function listResearchParticipantCurves(params: {
  participantId: number;
  language_pair_id?: number;
}): Promise<ResearchParticipantCurves> {
  const query = params.language_pair_id
    ? `?language_pair_id=${params.language_pair_id}`
    : "";
  return getJson<ResearchParticipantCurves>(
    `/api/research/participants/${params.participantId}/curves${query}`,
  );
}

export async function downloadDelayedRecallCsv(): Promise<string> {
  return downloadResearchCsv(
    "/api/research/exports/delayed-recall.csv",
    "delayed_recall_export.csv",
  );
}

export async function downloadLearningAttemptsCsv(): Promise<string> {
  return downloadResearchCsv(
    "/api/research/exports/learning-attempts.csv",
    "learning_attempts_export.csv",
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

async function downloadResearchCsv(path: string, fallbackFilename: string): Promise<string> {
  const response = await fetch(`${backendApiUrl()}${path}`, {
    headers: {
      Accept: "text/csv",
    },
    cache: "no-store",
  });
  if (!response.ok) {
    await throwExportError(response);
  }
  const blob = await response.blob();
  const filename = filenameFromDisposition(
    response.headers.get("Content-Disposition"),
  ) ?? fallbackFilename;
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  try {
    anchor.click();
  } finally {
    anchor.remove();
    URL.revokeObjectURL(objectUrl);
  }
  return filename;
}

async function parseResponse<T>(response: Response): Promise<T> {
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const code = data?.error?.code ?? "request_failed";
    const message =
      data?.error?.message ?? `Request failed with status ${response.status}`;
    throw new ResearchApiError(code, message, response.status);
  }
  return data as T;
}

async function throwExportError(response: Response): Promise<never> {
  const data = await response.json().catch(() => null);
  const code = data?.error?.code ?? "export_failed";
  const message =
    data?.error?.message ?? `Export failed with status ${response.status}`;
  throw new ResearchApiError(code, message, response.status);
}

function filenameFromDisposition(disposition: string | null): string | null {
  if (!disposition) {
    return null;
  }
  const utfMatch = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  if (utfMatch) {
    return decodeURIComponent(utfMatch[1].replace(/^"|"$/g, ""));
  }
  const match = /filename="?([^";]+)"?/i.exec(disposition);
  return match?.[1] ?? null;
}

export class ResearchApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}
