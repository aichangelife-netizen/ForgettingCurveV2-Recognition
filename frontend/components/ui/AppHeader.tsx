"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import React, { useEffect, useState } from "react";
import {
  readParticipantSession,
  subscribeToParticipantSession,
  type ParticipantSession,
} from "@/lib/session/participant-session";

const publicPrefixes = ["/participant/create", "/participant/resume"];

export function AppHeader() {
  const pathname = usePathname();
  const isResearchMode = pathname.startsWith("/research");
  const isPublicMode =
    pathname === "/" || publicPrefixes.some((prefix) => pathname.startsWith(prefix));
  const shouldReadSession = !isResearchMode && !publicPrefixes.some((prefix) => pathname.startsWith(prefix));
  const [session, setSession] = useState<ParticipantSession | null>(null);

  useEffect(() => {
    if (!shouldReadSession) {
      setSession(null);
      return;
    }

    function refreshSession() {
      setSession(readParticipantSession());
    }

    refreshSession();
    return subscribeToParticipantSession(refreshSession);
  }, [shouldReadSession]);

  const showParticipantNav = shouldReadSession && Boolean(session);

  return (
    <header className="app-header">
      <Link className="brand-link" href="/">
        ForgettingCurve V2
      </Link>
      <nav className="header-nav" aria-label="Primary navigation">
        {isResearchMode ? (
          <>
            <Link href="/research">Research</Link>
            <Link href="/research/participants">Participants</Link>
            <Link href="/research/languages">Languages</Link>
            <Link href="/research/language-pairs">Management</Link>
          </>
        ) : showParticipantNav ? (
          <>
            <Link href="/dashboard">Dashboard</Link>
            <Link href="/experiments/new">New Experiment</Link>
            <Link href="/curves">Curves</Link>
            <Link href="/participant/switch">Switch Participant</Link>
            <Link href="/research">Research</Link>
            <span className="header-session">{session?.displayName}</span>
          </>
        ) : isPublicMode ? (
          <>
            <Link href="/">Home</Link>
            <Link href="/research">Research</Link>
          </>
        ) : (
          <>
            <Link href="/dashboard">Dashboard</Link>
            <Link href="/experiments/new">New Experiment</Link>
            <Link href="/curves">Curves</Link>
            <Link href="/participant/switch">Switch Participant</Link>
            <Link href="/research">Research</Link>
          </>
        )}
      </nav>
    </header>
  );
}
