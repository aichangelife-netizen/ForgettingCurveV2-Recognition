import { backendApiUrl } from "./health";

export type Participant = {
  id: number;
  participant_code: string;
  display_name: string;
  created_at: string;
  updated_at: string;
};

export async function createParticipant(payload: {
  display_name: string;
}): Promise<Participant> {
  return sendJson<Participant>("/api/participants", "POST", payload);
}

export async function resumeParticipant(payload: {
  participant_code: string;
}): Promise<Participant> {
  return sendJson<Participant>(
    "/api/participant-sessions/resume",
    "POST",
    payload,
  );
}

export async function getParticipant(participantId: number): Promise<Participant> {
  const response = await fetch(`${backendApiUrl()}/api/participants/${participantId}`, {
    headers: {
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return parseResponse<Participant>(response);
}

async function sendJson<T>(
  path: string,
  method: "POST",
  payload: unknown,
): Promise<T> {
  const response = await fetch(`${backendApiUrl()}${path}`, {
    method,
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  return parseResponse<T>(response);
}

async function parseResponse<T>(response: Response): Promise<T> {
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const code = data?.error?.code ?? "request_failed";
    const message =
      data?.error?.message ?? `Request failed with status ${response.status}`;
    throw new ParticipantApiError(code, message, response.status);
  }
  return data as T;
}

export class ParticipantApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}
