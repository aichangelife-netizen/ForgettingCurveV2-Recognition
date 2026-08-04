"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import React, { useEffect, useMemo, useState } from "react";
import { PrimaryButton, SecondaryButton } from "@/components/ui/Buttons";
import { TextInput, SelectInput } from "@/components/ui/Inputs";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import {
  listResearchParticipants,
  type ResearchParticipantList,
  type ResearchParticipantSummary,
} from "@/lib/api/research";

const pageSize = 10;

export default function ResearchParticipantsPage() {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<ResearchParticipantList | null>(null);
  const [loadState, setLoadState] = useState<"loading" | "success" | "error">(
    "loading",
  );

  useEffect(() => {
    let ignore = false;
    setLoadState("loading");
    listResearchParticipants({
      search: appliedQuery,
      page,
      page_size: pageSize,
      latest_status: statusFilter || undefined,
    })
      .then((result) => {
        if (!ignore) {
          setData(result);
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
  }, [appliedQuery, page, statusFilter]);

  const totalPages = useMemo(() => {
    if (!data) {
      return 1;
    }
    return Math.max(1, Math.ceil(data.total_count / data.page_size));
  }, [data]);

  function applySearch() {
    setAppliedQuery(query.trim());
    setPage(1);
  }

  function navigateToParticipant(participantId: number) {
    router.push(`/research/participants/${participantId}`);
  }

  return (
    <PageContainer size="wide">
      <SectionHeader
        eyebrow="Read-only research"
        title="Research Participants"
        description="Browse real participant records and aggregate experiment state without reading participant browser storage."
      />
      <SurfaceCard>
        <div className="form-grid">
          <TextInput
            id="participant-search"
            label="Search participants"
            onChange={setQuery}
            onEnter={applySearch}
            placeholder="Internal ID, display name, or participant code"
            value={query}
          />
          <SelectInput
            id="latest-status"
            label="Latest status"
            onChange={(value) => {
              setStatusFilter(value);
              setPage(1);
            }}
            value={statusFilter}
          >
            <option value="">All statuses</option>
            <option value="draft">Draft</option>
            <option value="active">Active</option>
            <option value="completed">Completed</option>
            <option value="cancelled">Cancelled</option>
          </SelectInput>
        </div>
        <div className="form-actions">
          <PrimaryButton onClick={applySearch}>Search</PrimaryButton>
          <SecondaryButton
            onClick={() => {
              setQuery("");
              setAppliedQuery("");
              setStatusFilter("");
              setPage(1);
            }}
          >
            Clear
          </SecondaryButton>
        </div>
      </SurfaceCard>

      <SurfaceCard>
        {loadState === "loading" ? (
          <LoadingState label="Loading research participants..." />
        ) : null}
        {loadState === "error" ? (
          <ErrorState message="Research participants could not be loaded." />
        ) : null}
        {loadState === "success" && data?.items.length === 0 ? (
          <EmptyState
            title="No participants found"
            description="Try another internal ID, display name, participant code, or status filter."
          />
        ) : null}
        {loadState === "success" && data && data.items.length > 0 ? (
          <>
            <div className="table-scroll">
              <table aria-label="Real research participant list">
                <thead>
                  <tr>
                    <th scope="col">Internal ID</th>
                    <th scope="col">Display Name</th>
                    <th scope="col">Participant Code</th>
                    <th scope="col">Language Pairs</th>
                    <th scope="col">Experiments</th>
                    <th scope="col">Task Progress</th>
                    <th scope="col">Latest Status</th>
                    <th scope="col">Latest Curve</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((participant) => (
                    <ParticipantRow
                      key={participant.id}
                      onNavigate={navigateToParticipant}
                      participant={participant}
                    />
                  ))}
                </tbody>
              </table>
            </div>
            <div className="pagination-row" aria-label="Participant pagination">
              <span>
                Page {data.page} of {totalPages}, {data.total_count} participants
              </span>
              <div className="form-actions compact-actions">
                <SecondaryButton
                  disabled={page <= 1}
                  onClick={() => setPage((current) => Math.max(1, current - 1))}
                >
                  Previous
                </SecondaryButton>
                <SecondaryButton
                  disabled={page >= totalPages}
                  onClick={() => setPage((current) => current + 1)}
                >
                  Next
                </SecondaryButton>
              </div>
            </div>
          </>
        ) : null}
      </SurfaceCard>
    </PageContainer>
  );
}

function ParticipantRow({
  participant,
  onNavigate,
}: {
  participant: ResearchParticipantSummary;
  onNavigate: (participantId: number) => void;
}) {
  const href = `/research/participants/${participant.id}`;
  return (
    <tr
      className="clickable-row"
      data-href={href}
      onClick={(event) => {
        if ((event.target as HTMLElement).closest("a")) {
          return;
        }
        onNavigate(participant.id);
      }}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onNavigate(participant.id);
        }
      }}
      tabIndex={0}
    >
      <td>{participant.id}</td>
      <td>
        <Link href={href}>{participant.display_name}</Link>
      </td>
      <td>
        <Link href={href}>{participant.participant_code}</Link>
      </td>
      <td>{formatLanguagePairs(participant)}</td>
      <td>
        {participant.completed_experiment_count} / {participant.experiment_count}
      </td>
      <td>
        {participant.completed_task_count} / {participant.total_task_count}
      </td>
      <td>
        {participant.latest_experiment_status ? (
          <StatusBadge
            tone={
              participant.latest_experiment_status === "completed"
                ? "success"
                : "warning"
            }
          >
            {participant.latest_experiment_status}
          </StatusBadge>
        ) : (
          "No experiments"
        )}
      </td>
      <td>
        {participant.latest_curve_id
          ? `V${participant.latest_curve_version}`
          : "No curve"}
      </td>
    </tr>
  );
}

function formatLanguagePairs(participant: ResearchParticipantSummary): string {
  if (participant.language_pairs.length === 0) {
    return "None";
  }
  return participant.language_pairs.map((pair) => pair.display_name).join(", ");
}
