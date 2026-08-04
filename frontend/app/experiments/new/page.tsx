"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import React, { useEffect, useMemo, useState } from "react";
import { PrimaryButton, SecondaryButton } from "@/components/ui/Buttons";
import { SelectInput, TextInput } from "@/components/ui/Inputs";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { EmptyState, ErrorState, InlineNotice, LoadingState } from "@/components/ui/States";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { createExperimentDraft, ExperimentApiError } from "@/lib/api/experiments";
import {
  languagePairDirectionLabel,
  listLanguagePairs,
  type LanguagePair,
} from "@/lib/api/languages";
import { useParticipantSession } from "@/lib/session/use-participant-session";

type IntervalUnit = "seconds" | "minutes" | "hours" | "days";

type IntervalRow = {
  id: string;
  value: string;
  unit: IntervalUnit;
};

const UNIT_SECONDS: Record<IntervalUnit, number> = {
  seconds: 1,
  minutes: 60,
  hours: 3600,
  days: 86400,
};

const DEFAULT_INTERVALS: IntervalRow[] = [
  { id: "interval-1", value: "10", unit: "minutes" },
  { id: "interval-2", value: "1", unit: "hours" },
  { id: "interval-3", value: "1", unit: "days" },
  { id: "interval-4", value: "3", unit: "days" },
  { id: "interval-5", value: "7", unit: "days" },
];

export default function NewExperimentPage() {
  const router = useRouter();
  const sessionState = useParticipantSession();
  const session = sessionState.session;
  const [languagePairs, setLanguagePairs] = useState<LanguagePair[]>([]);
  const [loadState, setLoadState] = useState<"loading" | "success" | "error">(
    "loading",
  );
  const [selectedPairId, setSelectedPairId] = useState("");
  const [itemsPerTask, setItemsPerTask] = useState("1");
  const [intervalRows, setIntervalRows] =
    useState<IntervalRow[]>(DEFAULT_INTERVALS);
  const [submitState, setSubmitState] = useState<"idle" | "saving">("idle");
  const [errorMessage, setErrorMessage] = useState("");

  useEffect(() => {
    if (sessionState.status !== "ready") {
      return;
    }
    if (!sessionState.session) {
      router.replace("/");
      return;
    }

    let ignore = false;

    listLanguagePairs(true)
      .then((pairs) => {
        if (ignore) {
          return;
        }
        setLanguagePairs(pairs);
        setSelectedPairId(pairs[0] ? String(pairs[0].id) : "");
        setLoadState("success");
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

  const numericItemsPerTask = Number.parseInt(itemsPerTask, 10) || 0;
  const selectedPair = languagePairs.find((pair) => String(pair.id) === selectedPairId);
  const normalizedIntervals = useMemo(
    () => intervalRows.map((row) => intervalToSeconds(row)),
    [intervalRows],
  );
  const requiredVocabularyCount = intervalRows.length * Math.max(numericItemsPerTask, 0);
  const selectedPairLabel = selectedPair
    ? languagePairDirectionLabel(selectedPair)
    : "Selected pair";
  const availableVocabularyCount = selectedPair?.available_vocabulary_count ?? 0;
  const insufficientVocabulary =
    Boolean(selectedPair) &&
    requiredVocabularyCount > availableVocabularyCount;
  const insufficientVocabularyMessage =
    selectedPair && insufficientVocabulary
      ? `This design requires ${requiredVocabularyCount} active vocabulary items, but ${selectedPairLabel} currently has ${availableVocabularyCount}.`
      : "";
  const intervalError = validateIntervals(normalizedIntervals, intervalRows);
  const itemError =
    numericItemsPerTask < 1 || numericItemsPerTask > 100
      ? "Items per task must be between 1 and 100."
      : "";
  const canSubmit =
    loadState === "success" &&
    submitState === "idle" &&
    Boolean(selectedPair) &&
    !intervalError &&
    !itemError &&
    !insufficientVocabulary;

  function updateIntervalRow(id: string, patch: Partial<IntervalRow>) {
    setErrorMessage("");
    setIntervalRows((current) =>
      current.map((row) => (row.id === id ? { ...row, ...patch } : row)),
    );
  }

  function addIntervalRow() {
    if (intervalRows.length >= 10) {
      return;
    }
    setErrorMessage("");
    setIntervalRows((current) => [
      ...current,
      {
        id: `interval-${Date.now()}`,
        value: "",
        unit: "minutes",
      },
    ]);
  }

  function removeIntervalRow(id: string) {
    if (intervalRows.length <= 1) {
      return;
    }
    setErrorMessage("");
    setIntervalRows((current) => current.filter((row) => row.id !== id));
  }

  async function submitDraft(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canSubmit || !session || !selectedPair) {
      return;
    }

    setSubmitState("saving");
    setErrorMessage("");
    try {
      const experiment = await createExperimentDraft(session.participantId, {
        language_pair_id: selectedPair.id,
        items_per_task: numericItemsPerTask,
        intervals_seconds: normalizedIntervals as number[],
      });
      router.push(`/experiments/${experiment.id}`);
    } catch (error) {
      if (error instanceof ExperimentApiError) {
        setErrorMessage(error.message);
      } else {
        setErrorMessage("Experiment draft could not be created.");
      }
      setSubmitState("idle");
    }
  }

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

  if (loadState === "loading") {
    return (
      <PageContainer>
        <LoadingState label="Loading language pairs..." />
      </PageContainer>
    );
  }

  if (loadState === "error") {
    return (
      <PageContainer>
        <ErrorState message="The backend language-pair API did not respond." />
      </PageContainer>
    );
  }

  if (languagePairs.length === 0) {
    return (
      <PageContainer>
        <EmptyState
          title="No active language pairs"
          description="Create and activate a language pair in Research before configuring an experiment."
        />
      </PageContainer>
    );
  }

  return (
    <PageContainer>
      <SectionHeader
        eyebrow="Experiment design"
        title="Create Experiment"
        description="Create a persisted draft for the current participant. Vocabulary is assigned only when the draft is activated."
      />
      <InlineNotice title="Current participant">
        {session.displayName}, Participant Code {session.participantCode}.
      </InlineNotice>
      <SurfaceCard>
        <form className="form-stack" onSubmit={submitDraft}>
          <SelectInput
            id="language-pair"
            label="Language pair"
            onChange={(value) => {
              setErrorMessage("");
              setSelectedPairId(value);
            }}
            value={selectedPairId}
          >
            {languagePairs.map((pair) => (
              <option key={pair.id} value={pair.id}>
                {languagePairDirectionLabel(pair)} — {pair.available_vocabulary_count} active words
              </option>
            ))}
          </SelectInput>

          {selectedPair ? (
            <div className="calculation-card" aria-live="polite">
              <span>Required vocabulary: {requiredVocabularyCount}</span>
              <span>Available vocabulary: {availableVocabularyCount}</span>
              <span>Task count: {intervalRows.length}</span>
            </div>
          ) : null}

          <div className="table-scroll">
            <table aria-label="Active language-pair vocabulary availability">
              <thead>
                <tr>
                  <th>Language Pair</th>
                  <th>Active Words</th>
                </tr>
              </thead>
              <tbody>
                {languagePairs.map((pair) => (
                  <tr key={pair.id}>
                    <td>{languagePairDirectionLabel(pair)}</td>
                    <td>{pair.available_vocabulary_count} active words</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {insufficientVocabularyMessage ? (
            <p className="field-error" role="alert">
              {insufficientVocabularyMessage}
            </p>
          ) : null}

          <TextInput
            error={itemError || undefined}
            id="items-per-task"
            inputMode="numeric"
            label="Items per task"
            onChange={(value) => {
              setErrorMessage("");
              setItemsPerTask(value);
            }}
            value={itemsPerTask}
          />

          <fieldset className="interval-fieldset">
            <legend>Retention intervals</legend>
            <div className="interval-row-list">
              {intervalRows.map((row, index) => (
                <div className="interval-row" key={row.id}>
                  <TextInput
                    id={`interval-value-${index + 1}`}
                    inputMode="numeric"
                    label={`Task ${index + 1}`}
                    onChange={(value) => updateIntervalRow(row.id, { value })}
                    value={row.value}
                  />
                  <SelectInput
                    id={`interval-unit-${index + 1}`}
                    label="Unit"
                    onChange={(value) =>
                      updateIntervalRow(row.id, { unit: value as IntervalUnit })
                    }
                    value={row.unit}
                  >
                    <option value="seconds">Seconds</option>
                    <option value="minutes">Minutes</option>
                    <option value="hours">Hours</option>
                    <option value="days">Days</option>
                  </SelectInput>
                  <SecondaryButton
                    disabled={intervalRows.length <= 1}
                    onClick={() => removeIntervalRow(row.id)}
                  >
                    Remove
                  </SecondaryButton>
                </div>
              ))}
            </div>
            {intervalError ? <p className="field-error">{intervalError}</p> : null}
            <SecondaryButton
              disabled={intervalRows.length >= 10}
              onClick={addIntervalRow}
            >
              Add Interval
            </SecondaryButton>
          </fieldset>

          {insufficientVocabulary ? (
            <InlineNotice title="Insufficient vocabulary" tone="warning">
              {insufficientVocabularyMessage}
            </InlineNotice>
          ) : null}

          {errorMessage ? (
            <InlineNotice title="Experiment not created" tone="warning">
              {errorMessage}
            </InlineNotice>
          ) : null}

          <div className="form-actions">
            <PrimaryButton disabled={!canSubmit} type="submit">
              {submitState === "saving" ? "Creating..." : "Create Experiment"}
            </PrimaryButton>
            <Link className="text-link" href="/dashboard">
              Back to dashboard
            </Link>
          </div>
        </form>
      </SurfaceCard>
    </PageContainer>
  );
}

function intervalToSeconds(row: IntervalRow): number | null {
  if (!/^\d+$/.test(row.value.trim())) {
    return null;
  }
  const value = Number.parseInt(row.value, 10);
  if (value <= 0) {
    return null;
  }
  return value * UNIT_SECONDS[row.unit];
}

function validateIntervals(
  normalizedIntervals: Array<number | null>,
  rows: IntervalRow[],
): string {
  if (rows.length < 1 || rows.length > 10) {
    return "Task count must be between 1 and 10.";
  }
  if (normalizedIntervals.some((interval) => interval === null)) {
    return "Every retention interval must be a positive whole number.";
  }
  const intervals = normalizedIntervals as number[];
  if (intervals.some((interval) => interval > 365 * 24 * 60 * 60)) {
    return "Retention intervals may not exceed 365 days.";
  }
  if (new Set(intervals).size !== intervals.length) {
    return "Retention intervals must not repeat after unit conversion.";
  }
  return "";
}
