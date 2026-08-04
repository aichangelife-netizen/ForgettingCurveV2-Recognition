import { backendApiUrl } from "./health";
import type { LanguagePair } from "./languages";

export type ExperimentStatus = "draft" | "active" | "completed" | "cancelled";

export type TaskStatus =
  | "locked"
  | "ready"
  | "learning"
  | "activation_review"
  | "waiting"
  | "due"
  | "testing"
  | "completed";

export type ExperimentTask = {
  id: number;
  task_order: number;
  interval_seconds: number;
  status: TaskStatus;
  assigned_item_count: number;
  mastered_item_count: number;
  remaining_item_count: number;
  total_attempt_count: number;
  correct_attempt_count: number;
  created_at: string;
  started_at: string | null;
  activation_review_started_at: string | null;
  study_completed_at: string | null;
  mastery_check_started_at: string | null;
  activated_at: string | null;
  due_at: string | null;
  testing_started_at: string | null;
  completed_at: string | null;
};

export type Experiment = {
  id: number;
  participant_id: number;
  language_pair: LanguagePair;
  status: ExperimentStatus;
  task_count: number;
  items_per_task: number;
  required_vocabulary_count: number;
  available_vocabulary_count: number;
  random_seed: number;
  assignment_frozen_at: string | null;
  created_at: string;
  activated_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  tasks: ExperimentTask[];
};

export type ExperimentDraftPayload = {
  language_pair_id: number;
  items_per_task: number;
  intervals_seconds: number[];
  random_seed?: number;
};

export async function createExperimentDraft(
  participantId: number,
  payload: ExperimentDraftPayload,
): Promise<Experiment> {
  return sendJson<Experiment>(
    `/api/participants/${participantId}/experiments`,
    "POST",
    payload,
  );
}

export async function listParticipantExperiments(
  participantId: number,
): Promise<Experiment[]> {
  return getJson<Experiment[]>(`/api/participants/${participantId}/experiments`);
}

export async function getCurrentExperiment(
  participantId: number,
): Promise<Experiment> {
  return getJson<Experiment>(
    `/api/participants/${participantId}/experiments/current`,
  );
}

export async function getExperiment(experimentId: number): Promise<Experiment> {
  return getJson<Experiment>(`/api/experiments/${experimentId}`);
}

export async function activateExperiment(experimentId: number): Promise<Experiment> {
  return sendJson<Experiment>(`/api/experiments/${experimentId}/activate`, "POST");
}

export async function cancelExperiment(experimentId: number): Promise<Experiment> {
  return sendJson<Experiment>(`/api/experiments/${experimentId}/cancel`, "POST");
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

async function sendJson<T>(
  path: string,
  method: "POST",
  payload?: unknown,
): Promise<T> {
  const response = await fetch(`${backendApiUrl()}${path}`, {
    method,
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: payload ? JSON.stringify(payload) : undefined,
  });
  return parseResponse<T>(response);
}

async function parseResponse<T>(response: Response): Promise<T> {
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const code = data?.error?.code ?? "request_failed";
    const message =
      data?.error?.message ?? `Request failed with status ${response.status}`;
    throw new ExperimentApiError(code, message, response.status);
  }
  return data as T;
}

export class ExperimentApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}
