import { backendApiUrl } from "./health";
import type { LanguagePair } from "./languages";

export type ActivationReviewItem = {
  task_item_id: number;
  item_order: number;
  source_text: string;
  canonical_target_text: string;
  is_anchored: boolean;
  anchor_at: string | null;
  scheduled_at: string | null;
};

export type ActivationReview = {
  participant_id: number;
  experiment_id: number;
  task_id: number;
  language_pair: LanguagePair;
  task_order: number;
  interval_seconds: number;
  status: string;
  total_item_count: number;
  anchored_item_count: number;
  remaining_item_count: number;
  activation_review_started_at: string | null;
  activated_at: string | null;
  due_at: string | null;
  items: ActivationReviewItem[];
};

export type ActivationConfirm = {
  task_item_id: number;
  anchor_at: string;
  scheduled_at: string;
  anchored_item_count: number;
  remaining_item_count: number;
  task_status: string;
  task_activated_at: string | null;
  task_due_at: string | null;
  next_unlocked_task_id: number | null;
};

export type TaskSchedule = {
  participant_id: number;
  experiment_id: number;
  task_id: number;
  language_pair: LanguagePair;
  task_order: number;
  status: string;
  interval_seconds: number;
  activated_at: string | null;
  due_at: string | null;
  remaining_seconds: number;
  total_item_count: number;
  earliest_anchor_at: string | null;
  latest_anchor_at: string | null;
  earliest_scheduled_at: string | null;
  latest_scheduled_at: string | null;
  delayed_test_available: boolean;
};

export async function getActivationReview(
  participantId: number,
  taskId: number,
): Promise<ActivationReview> {
  return getJson<ActivationReview>(
    `/api/participants/${participantId}/tasks/${taskId}/activation-review`,
  );
}

export async function confirmActivationReviewItem(
  participantId: number,
  taskId: number,
  payload: { task_item_id: number; response_time_ms?: number },
): Promise<ActivationConfirm> {
  return sendJson<ActivationConfirm>(
    `/api/participants/${participantId}/tasks/${taskId}/activation-review/confirm`,
    "POST",
    payload,
  );
}

export async function getTaskSchedule(
  participantId: number,
  taskId: number,
): Promise<TaskSchedule> {
  return getJson<TaskSchedule>(
    `/api/participants/${participantId}/tasks/${taskId}/schedule`,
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
    throw new ActivationApiError(code, message, response.status);
  }
  return data as T;
}

export class ActivationApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}
