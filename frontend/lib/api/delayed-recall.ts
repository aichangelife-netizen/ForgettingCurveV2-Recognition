import { backendApiUrl } from "./health";
import type { LanguagePair } from "./languages";

export type DelayedTestState = {
  participant_id: number;
  experiment_id: number;
  task_id: number;
  task_order: number;
  status: string;
  interval_seconds: number;
  total_item_count: number;
  answered_item_count: number;
  remaining_item_count: number;
  testing_started_at: string | null;
  completed_at: string | null;
};

export type DelayedTestNextItem = {
  task_item_id: number;
  item_order: number;
  source_text: string;
  answer_options: string[];
  answered_item_count: number;
  remaining_item_count: number;
  total_item_count: number;
  prompt_sequence_number: number;
};

export type DelayedRecallAttempt = {
  attempt_id: number;
  response_recorded: boolean;
  answered_item_count: number;
  remaining_item_count: number;
  task_status: string;
  task_completed_at: string | null;
  experiment_status: string;
  experiment_completed_at: string | null;
};

export type DelayedTestResults = {
  participant_id: number;
  experiment_id: number;
  task_id: number;
  task_order: number;
  language_pair: LanguagePair;
  planned_interval_seconds: number;
  total_item_count: number;
  correct_count: number;
  incorrect_count: number;
  accuracy: number;
  testing_started_at: string | null;
  completed_at: string;
  min_actual_retention_seconds: number;
  max_actual_retention_seconds: number;
  mean_actual_retention_seconds: number;
  median_actual_retention_seconds: number;
  mean_lateness_seconds: number;
  valid_observation_count: number;
  excluded_observation_count: number;
};

export async function startDelayedTest(
  participantId: number,
  taskId: number,
): Promise<DelayedTestState> {
  return sendJson<DelayedTestState>(
    `/api/participants/${participantId}/tasks/${taskId}/delayed-test/start`,
    "POST",
  );
}

export async function getDelayedTestProgress(
  participantId: number,
  taskId: number,
): Promise<DelayedTestState> {
  return getJson<DelayedTestState>(
    `/api/participants/${participantId}/tasks/${taskId}/delayed-test/progress`,
  );
}

export async function getNextDelayedTestItem(
  participantId: number,
  taskId: number,
): Promise<DelayedTestNextItem> {
  return getJson<DelayedTestNextItem>(
    `/api/participants/${participantId}/tasks/${taskId}/delayed-test/next`,
  );
}

export async function submitDelayedRecallAttempt(
  participantId: number,
  taskId: number,
  payload: {
    task_item_id: number;
    user_answer: string;
    response_time_ms?: number;
  },
): Promise<DelayedRecallAttempt> {
  return sendJson<DelayedRecallAttempt>(
    `/api/participants/${participantId}/tasks/${taskId}/delayed-test/attempts`,
    "POST",
    payload,
  );
}

export async function getDelayedTestResults(
  participantId: number,
  taskId: number,
): Promise<DelayedTestResults> {
  return getJson<DelayedTestResults>(
    `/api/participants/${participantId}/tasks/${taskId}/delayed-test/results`,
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
    throw new DelayedRecallApiError(code, message, response.status);
  }
  return data as T;
}

export class DelayedRecallApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}
