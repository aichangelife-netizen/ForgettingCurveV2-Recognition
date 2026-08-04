"use client";

import { useEffect, useState } from "react";
import {
  readParticipantSession,
  subscribeToParticipantSession,
  type ParticipantSession,
} from "./participant-session";

export type ParticipantSessionState =
  | { status: "checking"; session: null }
  | { status: "ready"; session: ParticipantSession | null };

export function useParticipantSession(): ParticipantSessionState {
  const [state, setState] = useState<ParticipantSessionState>({
    status: "checking",
    session: null,
  });

  useEffect(() => {
    function refreshSession() {
      setState({
        status: "ready",
        session: readParticipantSession(),
      });
    }

    refreshSession();
    return subscribeToParticipantSession(refreshSession);
  }, []);

  return state;
}
