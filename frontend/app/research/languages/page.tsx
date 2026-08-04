"use client";

import React, { useEffect, useState } from "react";
import { PrimaryButton, SecondaryButton } from "@/components/ui/Buttons";
import { TextInput } from "@/components/ui/Inputs";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { EmptyState, ErrorState, InlineNotice, LoadingState } from "@/components/ui/States";
import {
  createLanguage,
  listResearchLanguages,
  updateLanguage,
  type Language,
} from "@/lib/api/languages";

export default function ResearchLanguagesPage() {
  const [languages, setLanguages] = useState<Language[]>([]);
  const [loadState, setLoadState] = useState<"loading" | "success" | "error">("loading");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [code, setCode] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [nativeName, setNativeName] = useState("");

  async function loadLanguages() {
    setLoadState("loading");
    try {
      setLanguages(await listResearchLanguages());
      setLoadState("success");
    } catch {
      setLoadState("error");
    }
  }

  useEffect(() => {
    void loadLanguages();
  }, []);

  async function submitLanguage(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setNotice("");
    if (!code.trim() || !displayName.trim() || !nativeName.trim()) {
      setError("Language code, display name, and native name are required.");
      return;
    }
    try {
      await createLanguage({
        language_code: code,
        display_name: displayName,
        native_name: nativeName,
      });
      setCode("");
      setDisplayName("");
      setNativeName("");
      setError("");
      setNotice("Language created.");
      await loadLanguages();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Language creation failed.");
    }
  }

  async function saveLanguage(language: Language) {
    const displayInput = document.getElementById(
      `language-display-${language.id}`,
    ) as HTMLInputElement | null;
    const nativeInput = document.getElementById(
      `language-native-${language.id}`,
    ) as HTMLInputElement | null;
    try {
      await updateLanguage(language.id, {
        display_name: displayInput?.value,
        native_name: nativeInput?.value,
      });
      setNotice("Language updated.");
      await loadLanguages();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Language update failed.");
    }
  }

  async function toggleLanguage(language: Language) {
    try {
      await updateLanguage(language.id, { is_active: !language.is_active });
      setNotice(language.is_active ? "Language deactivated." : "Language activated.");
      await loadLanguages();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Status update failed.");
    }
  }

  return (
    <PageContainer size="wide">
      <SectionHeader
        eyebrow="Research"
        title="Languages"
        description="Language codes are immutable after creation. Deactivate records instead of deleting them."
      />
      {notice ? <InlineNotice title="Saved" tone="success">{notice}</InlineNotice> : null}
      {error ? <InlineNotice title="Error" tone="warning">{error}</InlineNotice> : null}
      <SurfaceCard>
        <form className="form-stack" onSubmit={submitLanguage}>
          <div className="form-grid">
            <TextInput id="new-language-code" label="Language Code" value={code} onChange={setCode} placeholder="ja" />
            <TextInput id="new-language-display" label="Display Name" value={displayName} onChange={setDisplayName} placeholder="Japanese" />
            <TextInput id="new-language-native" label="Native Name" value={nativeName} onChange={setNativeName} placeholder="日本語" />
          </div>
          <PrimaryButton type="submit">Add Language</PrimaryButton>
        </form>
      </SurfaceCard>
      {loadState === "loading" ? <LoadingState label="Loading languages..." /> : null}
      {loadState === "error" ? <ErrorState message="Could not load languages." /> : null}
      {loadState === "success" && languages.length === 0 ? (
        <EmptyState title="No languages yet" description="Add the first language record." />
      ) : null}
      {loadState === "success" && languages.length > 0 ? (
        <SurfaceCard>
          <div className="table-scroll">
            <table>
              <caption>Research language records</caption>
              <thead>
                <tr>
                  <th>Internal ID</th>
                  <th>Language Code</th>
                  <th>Display Name</th>
                  <th>Native Name</th>
                  <th>Status</th>
                  <th>Created / Updated</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {languages.map((language) => (
                  <tr key={language.id}>
                    <td>{language.id}</td>
                    <td>{language.language_code}</td>
                    <td>
                      <input id={`language-display-${language.id}`} aria-label={`Display name for ${language.language_code}`} defaultValue={language.display_name} />
                    </td>
                    <td>
                      <input id={`language-native-${language.id}`} aria-label={`Native name for ${language.language_code}`} defaultValue={language.native_name} />
                    </td>
                    <td>
                      <StatusBadge tone={language.is_active ? "success" : "neutral"}>
                        {language.is_active ? "Active" : "Inactive"}
                      </StatusBadge>
                    </td>
                    <td>{language.created_at ?? "Available after API load"} / {language.updated_at ?? "Available after API load"}</td>
                    <td>
                      <div className="row-actions">
                        <SecondaryButton onClick={() => saveLanguage(language)}>Save</SecondaryButton>
                        <SecondaryButton onClick={() => toggleLanguage(language)}>
                          {language.is_active ? "Deactivate" : "Activate"}
                        </SecondaryButton>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </SurfaceCard>
      ) : null}
    </PageContainer>
  );
}
