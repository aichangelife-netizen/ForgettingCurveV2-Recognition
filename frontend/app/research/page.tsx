"use client";

import React, { useState } from "react";
import { PrimaryButton, SecondaryLinkButton } from "@/components/ui/Buttons";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { ErrorState, InlineNotice } from "@/components/ui/States";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import {
  downloadDelayedRecallCsv,
  downloadLearningAttemptsCsv,
} from "@/lib/api/research";

const researchLinks = [
  {
    href: "/research/participants",
    title: "Participants",
    description: "Open the real participant registry and drill-down workflow.",
  },
  {
    href: "/research/languages",
    title: "Languages",
    description: "Manage dynamic language records and active status.",
  },
  {
    href: "/research/language-pairs",
    title: "Language Pairs",
    description: "Create and manage directional source-target pairs.",
  },
  {
    href: "/research/vocabulary",
    title: "Vocabulary",
    description: "Manage vocabulary items and import CSV or JSON files.",
  },
];

export default function ResearchLandingPage() {
  const [downloading, setDownloading] = useState<"delayed" | "learning" | null>(
    null,
  );
  const [error, setError] = useState<string | null>(null);
  const [lastDownload, setLastDownload] = useState<string | null>(null);

  async function handleDownload(kind: "delayed" | "learning") {
    setError(null);
    setLastDownload(null);
    setDownloading(kind);
    try {
      const filename =
        kind === "delayed"
          ? await downloadDelayedRecallCsv()
          : await downloadLearningAttemptsCsv();
      setLastDownload(filename);
    } catch (downloadError) {
      setError(
        downloadError instanceof Error
          ? downloadError.message
          : "Export failed.",
      );
    } finally {
      setDownloading(null);
    }
  }

  return (
    <PageContainer>
      <SectionHeader
        eyebrow="Research"
        title="Research Management"
        description="Local-only researcher tools for prototype participants and real multilingual foundations."
      />
      <section className="task-grid" aria-label="Research areas">
        {researchLinks.map((link) => (
          <SurfaceCard key={link.href}>
            <h2>{link.title}</h2>
            <p className="lede">{link.description}</p>
            <SecondaryLinkButton href={link.href}>Open {link.title}</SecondaryLinkButton>
          </SurfaceCard>
        ))}
      </section>
      <section aria-label="Research data export">
        <SectionHeader
          eyebrow="Exports"
          title="Research Data Export"
          description="Download local CSV files for thesis and experiment analysis."
        />
        <InlineNotice title="Local-only privacy warning" tone="warning">
          Exports contain participant codes, aliases, answers, and experimental
          results. Use only on a local machine and do not expose these endpoints
          publicly.
        </InlineNotice>
        {error ? <ErrorState message={error} /> : null}
        {lastDownload ? (
          <InlineNotice title="Download prepared" tone="success">
            {lastDownload}
          </InlineNotice>
        ) : null}
        <div className="task-grid">
          <SurfaceCard>
            <h2>Delayed Recall CSV</h2>
            <p className="lede">
              One row per delayed-recall attempt, with retention timing,
              correctness, fitting eligibility, and curve membership counts.
            </p>
            <PrimaryButton
              disabled={downloading !== null}
              onClick={() => void handleDownload("delayed")}
            >
              {downloading === "delayed"
                ? "Preparing Delayed Recall CSV..."
                : "Download Delayed Recall CSV"}
            </PrimaryButton>
          </SurfaceCard>
          <SurfaceCard>
            <h2>Learning Attempts CSV</h2>
            <p className="lede">
              One row per learning attempt, including answer feedback snapshots
              and current item mastery counters.
            </p>
            <PrimaryButton
              disabled={downloading !== null}
              onClick={() => void handleDownload("learning")}
            >
              {downloading === "learning"
                ? "Preparing Learning Attempts CSV..."
                : "Download Learning Attempts CSV"}
            </PrimaryButton>
          </SurfaceCard>
        </div>
      </section>
    </PageContainer>
  );
}
