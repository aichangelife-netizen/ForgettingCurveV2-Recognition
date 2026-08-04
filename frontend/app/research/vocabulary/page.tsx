"use client";

import React, { useEffect, useState } from "react";
import { PrimaryButton, SecondaryButton, SecondaryLinkButton } from "@/components/ui/Buttons";
import { SelectInput, TextInput } from "@/components/ui/Inputs";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { ErrorState, InlineNotice, LoadingState } from "@/components/ui/States";
import {
  createVocabularyItem,
  listResearchLanguagePairs,
  listVocabulary,
  updateVocabularyItem,
  type LanguagePair,
  type VocabularyList,
} from "@/lib/api/languages";

type ActiveFilter = "all" | "active" | "inactive";

export default function ResearchVocabularyPage() {
  const [pairs, setPairs] = useState<LanguagePair[]>([]);
  const [selectedPairId, setSelectedPairId] = useState("");
  const [vocabulary, setVocabulary] = useState<VocabularyList | null>(null);
  const [sourceText, setSourceText] = useState("");
  const [targetText, setTargetText] = useState("");
  const [search, setSearch] = useState("");
  const [activeFilter, setActiveFilter] = useState<ActiveFilter>("all");
  const [page, setPage] = useState(1);
  const [loadState, setLoadState] = useState<"loading" | "success" | "error">("loading");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const selectedPair = pairs.find((pair) => String(pair.id) === selectedPairId);

  async function loadPairs() {
    setLoadState("loading");
    try {
      const nextPairs = await listResearchLanguagePairs();
      setPairs(nextPairs);
      setSelectedPairId((current) => current || String(nextPairs[0]?.id ?? ""));
      setLoadState("success");
    } catch {
      setLoadState("error");
    }
  }

  async function loadVocabulary(pairId = selectedPairId) {
    if (!pairId) {
      setVocabulary(null);
      return;
    }
    const active = activeFilter === "all" ? undefined : activeFilter === "active";
    setVocabulary(
      await listVocabulary({
        language_pair_id: Number(pairId),
        active,
        search,
        page,
        page_size: 10,
      }),
    );
  }

  useEffect(() => {
    void loadPairs();
  }, []);

  async function submitSearch(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPage(1);
    await loadVocabulary(selectedPairId);
  }

  async function submitItem(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedPairId || !sourceText.trim() || !targetText.trim()) {
      setError("Select a language pair and enter both vocabulary fields.");
      return;
    }
    try {
      await createVocabularyItem({
        language_pair_id: Number(selectedPairId),
        source_text: sourceText,
        canonical_target_text: targetText,
      });
      setSourceText("");
      setTargetText("");
      setError("");
      setNotice("Vocabulary item created.");
      await loadVocabulary();
      await loadPairs();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Vocabulary creation failed.");
    }
  }

  async function saveItem(itemId: number) {
    const source = document.getElementById(`vocab-source-${itemId}`) as HTMLInputElement | null;
    const target = document.getElementById(`vocab-target-${itemId}`) as HTMLInputElement | null;
    try {
      await updateVocabularyItem(itemId, {
        source_text: source?.value,
        canonical_target_text: target?.value,
      });
      setNotice("Vocabulary item updated.");
      await loadVocabulary();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Vocabulary update failed.");
    }
  }

  async function toggleItem(itemId: number, isActive: boolean) {
    try {
      await updateVocabularyItem(itemId, { is_active: !isActive });
      setNotice(isActive ? "Vocabulary item deactivated." : "Vocabulary item activated.");
      await loadVocabulary();
      await loadPairs();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Vocabulary status update failed.");
    }
  }

  useEffect(() => {
    if (!selectedPairId) {
      setVocabulary(null);
      return;
    }
    const active = activeFilter === "all" ? undefined : activeFilter === "active";
    listVocabulary({
      language_pair_id: Number(selectedPairId),
      active,
      search,
      page,
      page_size: 10,
    })
      .then(setVocabulary)
      .catch(() => setError("Vocabulary load failed."));
  }, [selectedPairId, activeFilter, page, search]);

  if (loadState === "loading") {
    return <PageContainer><LoadingState label="Loading vocabulary tools..." /></PageContainer>;
  }

  if (loadState === "error") {
    return <PageContainer><ErrorState message="Could not load vocabulary tools." /></PageContainer>;
  }

  return (
    <PageContainer size="wide">
      <SectionHeader
        eyebrow="Research"
        title="Vocabulary"
        description="Vocabulary belongs to one directional language pair. Correct or deactivate records instead of deleting them."
      />
      {notice ? <InlineNotice title="Saved" tone="success">{notice}</InlineNotice> : null}
      {error ? <InlineNotice title="Error" tone="warning">{error}</InlineNotice> : null}
      <SurfaceCard>
        <div className="form-actions">
          <SelectInput id="vocabulary-language-pair" label="Language Pair" value={selectedPairId} onChange={(value) => { setSelectedPairId(value); setPage(1); }}>
            <option value="">Select a language pair</option>
            {pairs.map((pair) => <option key={pair.id} value={pair.id}>{pair.display_name}</option>)}
          </SelectInput>
          <SecondaryLinkButton href="/research/vocabulary/import">Import Vocabulary</SecondaryLinkButton>
        </div>
        {selectedPair ? (
          <InlineNotice title="Selected pair">
            {selectedPair.source_language.display_name} to {selectedPair.target_language.display_name}. Active vocabulary count: {selectedPair.available_vocabulary_count}
          </InlineNotice>
        ) : (
          <InlineNotice title="Select a language pair" tone="warning">
            Choose a language pair before creating or listing vocabulary.
          </InlineNotice>
        )}
      </SurfaceCard>

      {selectedPair ? (
        <>
          <SurfaceCard>
            <form className="form-stack" onSubmit={submitSearch}>
              <div className="form-grid">
                <TextInput id="vocabulary-search" label="Search source or target text" value={search} onChange={setSearch} />
                <SelectInput id="vocabulary-active-filter" label="Status Filter" value={activeFilter} onChange={(value) => { setActiveFilter(value as ActiveFilter); setPage(1); }}>
                  <option value="all">All</option>
                  <option value="active">Active</option>
                  <option value="inactive">Inactive</option>
                </SelectInput>
              </div>
              <PrimaryButton type="submit">Search Vocabulary</PrimaryButton>
            </form>
          </SurfaceCard>
          <SurfaceCard>
            <form className="form-stack" onSubmit={submitItem}>
              <div className="form-grid">
                <TextInput id="new-source-text" label={`Source text — ${selectedPair.source_language.display_name}`} value={sourceText} onChange={setSourceText} />
                <TextInput id="new-target-text" label={`Canonical target text — ${selectedPair.target_language.display_name}`} value={targetText} onChange={setTargetText} />
              </div>
              <PrimaryButton type="submit">Create Vocabulary Item</PrimaryButton>
            </form>
          </SurfaceCard>
          <SurfaceCard>
            <p className="eyebrow">Results</p>
            <p>Total: {vocabulary?.total_count ?? 0}; Active: {vocabulary?.active_count ?? 0}; Inactive: {vocabulary?.inactive_count ?? 0}</p>
            <div className="table-scroll">
              <table>
                <caption>Vocabulary items</caption>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Source</th>
                    <th>Canonical Target</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {(vocabulary?.items ?? []).map((item) => (
                    <tr key={item.id}>
                      <td>{item.id}</td>
                      <td><input id={`vocab-source-${item.id}`} aria-label={`Source text ${item.id}`} defaultValue={item.source_text} /></td>
                      <td><input id={`vocab-target-${item.id}`} aria-label={`Canonical target text ${item.id}`} defaultValue={item.canonical_target_text} /></td>
                      <td><StatusBadge tone={item.is_active ? "success" : "neutral"}>{item.is_active ? "Active" : "Inactive"}</StatusBadge></td>
                      <td>
                        <div className="row-actions">
                          <SecondaryButton onClick={() => saveItem(item.id)}>Save</SecondaryButton>
                          <SecondaryButton onClick={() => toggleItem(item.id, item.is_active)}>{item.is_active ? "Deactivate" : "Activate"}</SecondaryButton>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </SurfaceCard>
        </>
      ) : null}
    </PageContainer>
  );
}
