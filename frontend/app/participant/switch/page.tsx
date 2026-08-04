"use client";

import { useRouter } from "next/navigation";
import React from "react";
import {
  PrimaryLinkButton,
  SecondaryButton,
  SecondaryLinkButton,
} from "@/components/ui/Buttons";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { LoadingState } from "@/components/ui/States";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { clearParticipantSession } from "@/lib/session/participant-session";
import { useParticipantSession } from "@/lib/session/use-participant-session";

export default function SwitchParticipantPage() {
  const router = useRouter();
  const sessionState = useParticipantSession();
  const session = sessionState.session;

  function forgetSession() {
    clearParticipantSession();
    router.push("/");
  }

  if (sessionState.status === "checking") {
    return (
      <PageContainer>
        <LoadingState label="Checking participant session..." />
      </PageContainer>
    );
  }

  return (
    <PageContainer size="narrow">
      <SectionHeader
        eyebrow="Browser session"
        title="Switch Participant"
        description="Change which participant this browser remembers."
      />

      {session ? (
        <SurfaceCard>
          <p className="eyebrow">Current participant</p>
          <h2>{session.displayName}</h2>
          <p>Participant Code {session.participantCode}</p>
          <div className="form-actions">
            <PrimaryLinkButton href="/participant/resume">
              Resume Another Participant
            </PrimaryLinkButton>
            <SecondaryLinkButton href="/participant/create">
              Create New Participant
            </SecondaryLinkButton>
            <SecondaryButton onClick={forgetSession}>
              Forget This Browser Session
            </SecondaryButton>
            <SecondaryLinkButton href="/dashboard">
              Cancel and Return to Dashboard
            </SecondaryLinkButton>
          </div>
        </SurfaceCard>
      ) : (
        <SurfaceCard>
          <p>No participant is stored in this browser.</p>
          <div className="form-actions">
            <PrimaryLinkButton href="/participant/create">
              Create New Participant
            </PrimaryLinkButton>
            <SecondaryLinkButton href="/participant/resume">
              Resume by Participant Code
            </SecondaryLinkButton>
          </div>
        </SurfaceCard>
      )}
    </PageContainer>
  );
}
