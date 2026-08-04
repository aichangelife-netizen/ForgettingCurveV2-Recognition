"use client";

import React, { useEffect, useState } from "react";
import {
  PrimaryLinkButton,
  SecondaryLinkButton,
} from "@/components/ui/Buttons";
import { PageContainer } from "@/components/ui/PageContainer";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { InlineNotice } from "@/components/ui/States";
import { getBackendHealth, type HealthStatus } from "@/lib/api/health";
import { useParticipantSession } from "@/lib/session/use-participant-session";

type HealthViewState =
  | { kind: "loading" }
  | { kind: "success"; health: HealthStatus }
  | { kind: "failure"; message: string };

export default function Home() {
  const sessionState = useParticipantSession();
  const [healthState, setHealthState] = useState<HealthViewState>({
    kind: "loading",
  });

  useEffect(() => {
    let ignore = false;

    getBackendHealth()
      .then((health) => {
        if (!ignore) {
          setHealthState({ kind: "success", health });
        }
      })
      .catch((error: unknown) => {
        if (!ignore) {
          setHealthState({
            kind: "failure",
            message:
              error instanceof Error
                ? error.message
                : "The local backend health check failed.",
          });
        }
      });

    return () => {
      ignore = true;
    };
  }, []);

  return (
    <PageContainer>
      <section className="hero-grid" aria-labelledby="page-title">
        <div>
          <p className="eyebrow">Personal retention research</p>
          <h1 id="page-title">ForgettingCurve V2</h1>
          <p className="lede">
            Participants study vocabulary in smaller frozen task groups. Later
            stages will add delayed recall observations and personal forgetting
            curves.
          </p>
          {sessionState.status === "ready" && sessionState.session ? (
            <div className="session-panel" aria-label="Current participant">
              <p className="eyebrow">Welcome back</p>
              <h2>{sessionState.session.displayName}</h2>
              <p>Participant Code {sessionState.session.participantCode}</p>
              <div className="actions" aria-label="Participant actions">
                <PrimaryLinkButton href="/dashboard">Open Dashboard</PrimaryLinkButton>
                <SecondaryLinkButton href="/experiments/new">
                  New Experiment
                </SecondaryLinkButton>
                <SecondaryLinkButton href="/participant/switch">
                  Switch Participant
                </SecondaryLinkButton>
                <SecondaryLinkButton href="/research">Research</SecondaryLinkButton>
              </div>
            </div>
          ) : (
            <div className="actions" aria-label="No-session actions">
              <PrimaryLinkButton href="/participant/create">
                Create New Participant
              </PrimaryLinkButton>
              <SecondaryLinkButton href="/participant/resume">
                Resume by Participant Code
              </SecondaryLinkButton>
              <SecondaryLinkButton href="/research">Research</SecondaryLinkButton>
            </div>
          )}
        </div>

        <SurfaceCard className="home-flow-card">
          <p className="eyebrow">Current flow</p>
          <ol className="flow-list">
            <li>
              <strong>Study one task</strong>
              <span>Focused cards instead of one long vocabulary block.</span>
            </li>
            <li>
              <strong>Master each item</strong>
              <span>Two consecutive correct answers complete learning.</span>
            </li>
            <li>
              <strong>Pause at activation review</strong>
              <span>Delayed scheduling belongs to a later stage.</span>
            </li>
          </ol>
        </SurfaceCard>
      </section>

      <section className="secondary-region" aria-labelledby="health-title">
        <div>
          <p className="eyebrow">Local backend</p>
          <h2 id="health-title">Health status</h2>
        </div>
        <HealthStatusPanel healthState={healthState} />
      </section>
    </PageContainer>
  );
}

function HealthStatusPanel({
  healthState,
}: {
  healthState: HealthViewState;
}) {
  if (healthState.kind === "loading") {
    return <InlineNotice title="Checking">Local backend health...</InlineNotice>;
  }

  if (healthState.kind === "failure") {
    return (
      <div className="inline-notice warning" role="alert">
        <strong>Backend unavailable</strong>
        <span>{healthState.message}</span>
      </div>
    );
  }

  return (
    <InlineNotice title={healthState.health.status} tone="success">
      {healthState.health.service}
    </InlineNotice>
  );
}
