export const PARTICIPANT_SESSION_STORAGE_KEY =
  "forgetting_curve_v2_participant_session";

export type ParticipantSession = {
  version: 1;
  participantId: number;
  participantCode: string;
  displayName: string;
};

const SESSION_EVENT = "forgetting-curve-v2-participant-session-change";

export function readParticipantSession(): ParticipantSession | null {
  if (!canUseLocalStorage()) {
    return null;
  }

  const rawValue = window.localStorage.getItem(PARTICIPANT_SESSION_STORAGE_KEY);
  if (!rawValue) {
    return null;
  }

  try {
    const parsed = JSON.parse(rawValue) as unknown;
    if (isParticipantSession(parsed)) {
      return parsed;
    }
  } catch {
    // Invalid local data is cleared below and treated as no active session.
  }

  clearParticipantSession();
  return null;
}

export function writeParticipantSession(session: ParticipantSession): void {
  if (!canUseLocalStorage()) {
    return;
  }

  window.localStorage.setItem(
    PARTICIPANT_SESSION_STORAGE_KEY,
    JSON.stringify(session),
  );
  emitSessionChange();
}

export function clearParticipantSession(): void {
  if (!canUseLocalStorage()) {
    return;
  }

  window.localStorage.removeItem(PARTICIPANT_SESSION_STORAGE_KEY);
  emitSessionChange();
}

export function subscribeToParticipantSession(
  callback: () => void,
): () => void {
  if (typeof window === "undefined") {
    return () => {};
  }

  window.addEventListener(SESSION_EVENT, callback);
  window.addEventListener("storage", callback);
  return () => {
    window.removeEventListener(SESSION_EVENT, callback);
    window.removeEventListener("storage", callback);
  };
}

export function participantToSession(participant: {
  id: number;
  participant_code: string;
  display_name: string;
}): ParticipantSession {
  return {
    version: 1,
    participantId: participant.id,
    participantCode: participant.participant_code,
    displayName: participant.display_name,
  };
}

function canUseLocalStorage(): boolean {
  return typeof window !== "undefined" && typeof window.localStorage !== "undefined";
}

function emitSessionChange(): void {
  window.dispatchEvent(new Event(SESSION_EVENT));
}

function isParticipantSession(value: unknown): value is ParticipantSession {
  if (!value || typeof value !== "object") {
    return false;
  }
  const candidate = value as Partial<ParticipantSession>;
  return (
    candidate.version === 1 &&
    typeof candidate.participantId === "number" &&
    Number.isInteger(candidate.participantId) &&
    candidate.participantId > 0 &&
    typeof candidate.participantCode === "string" &&
    /^P-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{8}$/.test(candidate.participantCode) &&
    typeof candidate.displayName === "string" &&
    candidate.displayName.trim().length > 0
  );
}
