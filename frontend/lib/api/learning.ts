import { backendApiUrl } from "./health";
import type { LanguagePair } from "./languages";

export type LearningProgress = {
  participant_id: number;
  experiment_id: number;
  task_id: number;
  item_count: number;
  mastered_item_count: number;
  remaining_item_count: number;
  total_attempt_count: number;
  correct_attempt_count: number;
  task_status: string;
  started_at: string | null;
  study_completed_at: string | null;
  mastery_check_started_at: string | null;
  activation_review_started_at: string | null;
};

export type LearningTaskSummary = {
  participant_id: number;
  experiment_id: number;
  task_id: number;
  language_pair: LanguagePair;
  task_order: number;
  interval_seconds: number;
  status: string;
  item_count: number;
  progress: LearningProgress;
};

export type LearningMaterial = {
  task_item_id: number;
  item_order: number;
  source_text_snapshot: string;
  canonical_target_text_snapshot: string;
  is_mastered: boolean;
};

export type LearningMaterials = {
  participant_id: number;
  experiment_id: number;
  task_id: number;
  language_pair: LanguagePair;
  task_order: number;
  interval_seconds: number;
  item_count: number;
  started_at: string | null;
  study_completed_at: string | null;
  mastery_check_started_at: string | null;
  activation_review_started_at: string | null;
  materials: LearningMaterial[];
};

export type LearningNextItem = {
  task_item_id: number | null;
  item_order: number | null;
  source_text: string | null;
  answer_options: string[];
  attempt_count: number | null;
  consecutive_correct_count: number | null;
  mastery_threshold: number;
  progress: LearningProgress;
};

export type LearningAttempt = {
  attempt_id: number;
  is_correct: boolean;
  canonical_target_text: string;
  normalized_answer: string;
  normalized_canonical_answer: string;
  attempt_count: number;
  correct_count: number;
  consecutive_correct_count: number;
  is_mastered: boolean;
  mastered_at: string | null;
  mastered_item_count: number;
  remaining_item_count: number;
  mastery_threshold: number;
  task_status: string;
  progress: LearningProgress;
};

export async function startTask(
  participantId: number,
  taskId: number,
): Promise<LearningTaskSummary> {
  return sendJson<LearningTaskSummary>(
    `/api/participants/${participantId}/tasks/${taskId}/start`,
    "POST",
  );
}

export async function getLearningMaterials(
  participantId: number,
  taskId: number,
): Promise<LearningMaterials> {
  return getJson<LearningMaterials>(
    `/api/participants/${participantId}/tasks/${taskId}/learning/materials`,
  );
}

export async function beginMasteryCheck(
  participantId: number,
  taskId: number,
): Promise<LearningTaskSummary> {
  return sendJson<LearningTaskSummary>(
    `/api/participants/${participantId}/tasks/${taskId}/learning/begin-check`,
    "POST",
  );
}

export async function getLearningProgress(
  participantId: number,
  taskId: number,
): Promise<LearningProgress> {
  return getJson<LearningProgress>(
    `/api/participants/${participantId}/tasks/${taskId}/learning/progress`,
  );
}

export async function getNextLearningItem(
  participantId: number,
  taskId: number,
): Promise<LearningNextItem> {
  return getJson<LearningNextItem>(
    `/api/participants/${participantId}/tasks/${taskId}/learning/next`,
  );
}

export async function submitLearningAttempt(
  participantId: number,
  taskId: number,
  payload: {
    task_item_id: number;
    user_answer: string;
    response_time_ms?: number;
  },
): Promise<LearningAttempt> {
  return sendJson<LearningAttempt>(
    `/api/participants/${participantId}/tasks/${taskId}/learning/attempts`,
    "POST",
    payload,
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
    throw new LearningApiError(code, message, response.status);
  }
  return data as T;
}

export class LearningApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}
