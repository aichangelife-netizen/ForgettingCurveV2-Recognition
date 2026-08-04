"use client";

import { useRouter } from "next/navigation";
import React, { useEffect, useMemo, useState } from "react";
import { PrimaryLinkButton, SecondaryLinkButton } from "@/components/ui/Buttons";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { listCurves, type CurveModel } from "@/lib/api/curves";
import { languagePairDirectionLabel } from "@/lib/api/languages";
import { useParticipantSession } from "@/lib/session/use-participant-session";

export default function CurvesListPage() {
  const router = useRouter();
  const sessionState = useParticipantSession();
  const session = sessionState.session;
  const [curves, setCurves] = useState<CurveModel[]>([]);
  const [loadState, setLoadState] = useState<"loading" | "success" | "error">("loading");

  useEffect(() => {
    if (sessionState.status !== "ready") {
      return;
    }
    if (!sessionState.session) {
      router.replace("/");
      return;
    }

    let ignore = false;
    listCurves(sessionState.session.participantId)
      .then((loadedCurves) => {
        if (!ignore) {
          setCurves(loadedCurves);
          setLoadState("success");
        }
      })
      .catch(() => {
        if (!ignore) {
          setLoadState("error");
        }
      });
    return () => {
      ignore = true;
    };
  }, [router, sessionState]);

  const grouped = useMemo(() => groupByLanguagePair(curves), [curves]);

  if (sessionState.status === "checking") {
    return (
      <PageContainer>
        <LoadingState label="Checking participant session..." />
      </PageContainer>
    );
  }

  if (!session) {
    return (
      <PageContainer>
        <LoadingState label="Redirecting to participant start..." />
      </PageContainer>
    );
  }

  return (
    <PageContainer size="wide">
      <SectionHeader
        eyebrow="Personal curves"
        title="Curve History"
        description={`${session.displayName}'s fitted forgetting curves by language pair.`}
      />

      {loadState === "loading" ? <LoadingState label="Loading curves..." /> : null}
      {loadState === "error" ? (
        <ErrorState message="Personal curves could not be loaded." />
      ) : null}
      {loadState === "success" && curves.length === 0 ? (
        <EmptyState
          title="No personal curves yet"
          description="Complete five eligible delayed-test time points, then generate a curve from a completed experiment."
        />
      ) : null}

      {grouped.map((group) => (
        <SurfaceCard key={group.languagePairId}>
          <div className="detail-header">
            <div>
              <p className="eyebrow">Language pair</p>
              <h2>{group.displayName}</h2>
            </div>
            <StatusBadge tone="success">Latest V{group.curves[0].version}</StatusBadge>
          </div>
          <div className="table-scroll">
            <table aria-label={`${group.displayName} curve versions`}>
              <thead>
                <tr>
                  <th>Version</th>
                  <th>Trigger experiment</th>
                  <th>T</th>
                  <th>c</th>
                  <th>Observations</th>
                  <th>Fitted</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {group.curves.map((curve) => (
                  <tr key={curve.id}>
                    <td>V{curve.version}</td>
                    <td>Experiment {curve.trigger_experiment.id}</td>
                    <td>{formatNumber(curve.time_scale_T_seconds)}s</td>
                    <td>{formatNumber(curve.shape_c)}</td>
                    <td>{curve.valid_observation_count}</td>
                    <td>{formatDateTime(curve.fitted_at)}</td>
                    <td>
                      <PrimaryLinkButton href={`/curves/${curve.id}`}>
                        View Curve
                      </PrimaryLinkButton>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </SurfaceCard>
      ))}

      <SurfaceCard>
        <div className="form-actions">
          <SecondaryLinkButton href="/dashboard">Return Dashboard</SecondaryLinkButton>
        </div>
      </SurfaceCard>
    </PageContainer>
  );
}

function groupByLanguagePair(curves: CurveModel[]) {
  const groups = new Map<
    number,
    { languagePairId: number; displayName: string; curves: CurveModel[] }
  >();
  for (const curve of curves) {
    const group = groups.get(curve.language_pair.id) ?? {
      languagePairId: curve.language_pair.id,
      displayName: languagePairDirectionLabel(curve.language_pair),
      curves: [],
    };
    group.curves.push(curve);
    groups.set(curve.language_pair.id, group);
  }
  return Array.from(groups.values()).map((group) => ({
    ...group,
    curves: group.curves.sort((first, second) => second.version - first.version),
  }));
}

function formatDateTime(value: string): string {
  return new Intl.DateTimeFormat("en", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat("en", {
    maximumFractionDigits: 3,
  }).format(value);
}
