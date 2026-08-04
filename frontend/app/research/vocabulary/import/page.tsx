"use client";

import Link from "next/link";
import React, { useEffect, useState } from "react";
import { PrimaryButton } from "@/components/ui/Buttons";
import { SelectInput } from "@/components/ui/Inputs";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { ErrorState, InlineNotice, LoadingState } from "@/components/ui/States";
import {
  executeVocabularyImport,
  listLanguagePairs,
  previewVocabularyImport,
  type ImportResult,
  type LanguagePair,
} from "@/lib/api/languages";

export default function VocabularyImportPage() {
  const [pairs, setPairs] = useState<LanguagePair[]>([]);
  const [selectedPairId, setSelectedPairId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [duplicatePolicy, setDuplicatePolicy] = useState<"skip" | "error">("skip");
  const [preview, setPreview] = useState<ImportResult | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [loadState, setLoadState] = useState<"loading" | "success" | "error">("loading");
  const [error, setError] = useState("");

  useEffect(() => {
    listLanguagePairs(true)
      .then((nextPairs) => {
        setPairs(nextPairs);
        setSelectedPairId(String(nextPairs[0]?.id ?? ""));
        setLoadState("success");
      })
      .catch(() => setLoadState("error"));
  }, []);

  async function runPreview(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setResult(null);
    if (!file || !selectedPairId) {
      setError("Select a language pair and file before previewing.");
      return;
    }
    try {
      setPreview(await previewVocabularyImport({
        language_pair_id: Number(selectedPairId),
        file,
        duplicate_policy: duplicatePolicy,
      }));
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Import preview failed.");
    }
  }

  async function runImport() {
    if (!file || !selectedPairId) {
      return;
    }
    try {
      setResult(await executeVocabularyImport({
        language_pair_id: Number(selectedPairId),
        file,
        duplicate_policy: duplicatePolicy,
      }));
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Import failed.");
    }
  }

  if (loadState === "loading") {
    return <PageContainer><LoadingState label="Loading import options..." /></PageContainer>;
  }

  if (loadState === "error") {
    return <PageContainer><ErrorState message="Could not load active language pairs." /></PageContainer>;
  }

  const canImport = Boolean(preview && preview.error_rows === 0);

  return (
    <PageContainer>
      <SectionHeader
        eyebrow="Research"
        title="Vocabulary Import"
        description="Preview UTF-8 CSV or JSON before inserting vocabulary rows."
      />
      {error ? <InlineNotice title="Error" tone="warning">{error}</InlineNotice> : null}
      <SurfaceCard>
        <form className="form-stack" onSubmit={runPreview}>
          <SelectInput id="import-language-pair" label="Active Language Pair" value={selectedPairId} onChange={setSelectedPairId}>
            {pairs.map((pair) => <option key={pair.id} value={pair.id}>{pair.display_name}</option>)}
          </SelectInput>
          <SelectInput id="duplicate-policy" label="Duplicate Policy" value={duplicatePolicy} onChange={(value) => setDuplicatePolicy(value as "skip" | "error")}>
            <option value="skip">Skip existing duplicates</option>
            <option value="error">Block duplicates</option>
          </SelectInput>
          <div className="field">
            <label htmlFor="vocabulary-import-file">CSV or JSON file</label>
            <input
              id="vocabulary-import-file"
              type="file"
              accept=".csv,.json,text/csv,application/json"
              onChange={(event) => {
                setFile(event.target.files?.[0] ?? null);
                setPreview(null);
                setResult(null);
              }}
            />
          </div>
          <pre className="code-sample">source_text,canonical_target_text{"\n"}苹果,apple{"\n"}房子,house</pre>
          <PrimaryButton type="submit">Run Dry-Run Preview</PrimaryButton>
        </form>
      </SurfaceCard>

      {preview ? (
        <SurfaceCard>
          <h2>Preview</h2>
          <p>Total rows: {preview.total_rows}; Valid rows: {preview.valid_rows}; Duplicate rows: {preview.skipped_duplicate_rows}; Error rows: {preview.error_rows}</p>
          {preview.errors.length > 0 ? (
            <div className="table-scroll">
              <table>
                <caption>Import row errors</caption>
                <thead><tr><th>Row</th><th>Field</th><th>Error</th><th>Message</th></tr></thead>
                <tbody>{preview.errors.map((rowError) => (
                  <tr key={`${rowError.row_number}-${rowError.error_code}`}>
                    <td>{rowError.row_number}</td>
                    <td>{rowError.field ?? "Row"}</td>
                    <td>{rowError.error_code}</td>
                    <td>{rowError.message}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          ) : null}
          <div className="form-actions">
            <PrimaryButton disabled={!canImport} onClick={runImport}>Import</PrimaryButton>
          </div>
        </SurfaceCard>
      ) : null}

      {result ? (
        <InlineNotice title="Import complete" tone="success">
          Inserted {result.inserted_rows}; skipped duplicates {result.skipped_duplicate_rows}.{" "}
          <Link href={`/research/vocabulary`}>Open vocabulary list</Link>
        </InlineNotice>
      ) : null}
    </PageContainer>
  );
}
