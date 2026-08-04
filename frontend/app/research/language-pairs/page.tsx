"use client";

import React, { useEffect, useState } from "react";
import { PrimaryButton, SecondaryButton } from "@/components/ui/Buttons";
import { SelectInput, TextInput } from "@/components/ui/Inputs";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { ErrorState, InlineNotice, LoadingState } from "@/components/ui/States";
import {
  createLanguagePair,
  listResearchLanguagePairs,
  listResearchLanguages,
  updateLanguagePair,
  type Language,
  type LanguagePair,
} from "@/lib/api/languages";

export default function ResearchLanguagePairsPage() {
  const [languages, setLanguages] = useState<Language[]>([]);
  const [pairs, setPairs] = useState<LanguagePair[]>([]);
  const [sourceId, setSourceId] = useState("");
  const [targetId, setTargetId] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [loadState, setLoadState] = useState<"loading" | "success" | "error">("loading");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  async function loadData() {
    setLoadState("loading");
    try {
      const [nextLanguages, nextPairs] = await Promise.all([
        listResearchLanguages(),
        listResearchLanguagePairs(),
      ]);
      setLanguages(nextLanguages);
      setPairs(nextPairs);
      setSourceId(String(nextLanguages[0]?.id ?? ""));
      setTargetId(String(nextLanguages[1]?.id ?? nextLanguages[0]?.id ?? ""));
      setLoadState("success");
    } catch {
      setLoadState("error");
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  async function submitPair(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!sourceId || !targetId || sourceId === targetId) {
      setError("Choose two different source and target languages.");
      return;
    }
    try {
      await createLanguagePair({
        source_language_id: Number(sourceId),
        target_language_id: Number(targetId),
        display_name: displayName,
      });
      setDisplayName("");
      setError("");
      setNotice("Language pair created.");
      await loadData();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Pair creation failed.");
    }
  }

  async function savePair(pair: LanguagePair) {
    const input = document.getElementById(`pair-display-${pair.id}`) as HTMLInputElement | null;
    try {
      await updateLanguagePair(pair.id, { display_name: input?.value });
      setNotice("Language pair updated.");
      await loadData();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Pair update failed.");
    }
  }

  async function togglePair(pair: LanguagePair) {
    try {
      await updateLanguagePair(pair.id, { is_active: !pair.is_active });
      setNotice(pair.is_active ? "Language pair deactivated." : "Language pair activated.");
      await loadData();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Status update failed.");
    }
  }

  if (loadState === "loading") {
    return <PageContainer><LoadingState label="Loading language pairs..." /></PageContainer>;
  }

  if (loadState === "error") {
    return <PageContainer><ErrorState message="Could not load language-pair management data." /></PageContainer>;
  }

  return (
    <PageContainer size="wide">
      <SectionHeader
        eyebrow="Research"
        title="Language Pairs"
        description="Source and target languages are immutable after creation. Direction matters."
      />
      {notice ? <InlineNotice title="Saved" tone="success">{notice}</InlineNotice> : null}
      {error ? <InlineNotice title="Error" tone="warning">{error}</InlineNotice> : null}
      <SurfaceCard>
        <form className="form-stack" onSubmit={submitPair}>
          <div className="form-grid">
            <SelectInput id="source-language" label="Source Language" value={sourceId} onChange={setSourceId}>
              {languages.map((language) => <option key={language.id} value={language.id}>{language.display_name}</option>)}
            </SelectInput>
            <SelectInput id="target-language" label="Target Language" value={targetId} onChange={setTargetId}>
              {languages.map((language) => <option key={language.id} value={language.id}>{language.display_name}</option>)}
            </SelectInput>
            <TextInput id="pair-display-name" label="Optional Display Name" value={displayName} onChange={setDisplayName} placeholder="Japanese → English" />
          </div>
          <PrimaryButton type="submit">Create Language Pair</PrimaryButton>
        </form>
      </SurfaceCard>
      <SurfaceCard>
        <div className="table-scroll">
          <table>
            <caption>Research language-pair records</caption>
            <thead>
              <tr>
                <th>Internal ID</th>
                <th>Source Language</th>
                <th>Target Language</th>
                <th>Display Name</th>
                <th>Active Vocabulary Count</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {pairs.map((pair) => (
                <tr key={pair.id}>
                  <td>{pair.id}</td>
                  <td>{pair.source_language.display_name}</td>
                  <td>{pair.target_language.display_name}</td>
                  <td><input id={`pair-display-${pair.id}`} aria-label={`Display name for pair ${pair.id}`} defaultValue={pair.display_name} /></td>
                  <td>{pair.available_vocabulary_count}</td>
                  <td><StatusBadge tone={pair.is_active ? "success" : "neutral"}>{pair.is_active ? "Active" : "Inactive"}</StatusBadge></td>
                  <td>
                    <div className="row-actions">
                      <SecondaryButton onClick={() => savePair(pair)}>Save</SecondaryButton>
                      <SecondaryButton onClick={() => togglePair(pair)}>{pair.is_active ? "Deactivate" : "Activate"}</SecondaryButton>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SurfaceCard>
    </PageContainer>
  );
}
