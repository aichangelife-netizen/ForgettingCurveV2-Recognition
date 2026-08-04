import { backendApiUrl } from "./health";

export type Language = {
  id: number;
  language_code: string;
  display_name: string;
  native_name: string;
  is_active: boolean;
  created_at?: string;
  updated_at?: string;
};

export type LanguageSummary = {
  id: number;
  language_code: string;
  display_name: string;
  native_name: string;
};

export type LanguagePair = {
  id: number;
  source_language: LanguageSummary;
  target_language: LanguageSummary;
  display_name: string;
  is_active: boolean;
  available_vocabulary_count: number;
  created_at?: string;
  updated_at?: string;
};

export function languagePairDirectionLabel(pair: LanguagePair): string {
  return `${pair.source_language.display_name} → ${pair.target_language.display_name}`;
}

export type VocabularyItem = {
  id: number;
  language_pair_id: number;
  source_text: string;
  canonical_target_text: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

export type VocabularyList = {
  items: VocabularyItem[];
  page: number;
  page_size: number;
  total_count: number;
  active_count: number;
  inactive_count: number;
};

export type ImportResult = {
  language_pair_id: number;
  file_name: string;
  dry_run: boolean;
  total_rows: number;
  valid_rows: number;
  inserted_rows: number;
  skipped_duplicate_rows: number;
  error_rows: number;
  errors: Array<{
    row_number: number;
    field: string | null;
    error_code: string;
    message: string;
  }>;
  preview_rows: Array<{
    row_number: number;
    source_text: string;
    canonical_target_text: string;
    is_active: boolean;
    action: "insert" | "skip_duplicate";
  }>;
};

export async function listLanguages(active?: boolean): Promise<Language[]> {
  return getJson<Language[]>(`/api/languages${activeQuery(active)}`);
}

export async function listResearchLanguages(): Promise<Language[]> {
  return getJson<Language[]>("/api/research/languages");
}

export async function createLanguage(payload: {
  language_code: string;
  display_name: string;
  native_name: string;
}): Promise<Language> {
  return sendJson<Language>("/api/research/languages", "POST", payload);
}

export async function updateLanguage(
  languageId: number,
  payload: {
    display_name?: string;
    native_name?: string;
    is_active?: boolean;
  },
): Promise<Language> {
  return sendJson<Language>(`/api/research/languages/${languageId}`, "PATCH", payload);
}

export async function listLanguagePairs(active?: boolean): Promise<LanguagePair[]> {
  return getJson<LanguagePair[]>(`/api/language-pairs${activeQuery(active)}`);
}

export async function listResearchLanguagePairs(): Promise<LanguagePair[]> {
  return getJson<LanguagePair[]>("/api/research/language-pairs");
}

export async function getLanguagePair(languagePairId: number): Promise<LanguagePair> {
  return getJson<LanguagePair>(`/api/language-pairs/${languagePairId}`);
}

export async function createLanguagePair(payload: {
  source_language_id: number;
  target_language_id: number;
  display_name?: string;
}): Promise<LanguagePair> {
  return sendJson<LanguagePair>("/api/research/language-pairs", "POST", payload);
}

export async function updateLanguagePair(
  languagePairId: number,
  payload: {
    display_name?: string;
    is_active?: boolean;
  },
): Promise<LanguagePair> {
  return sendJson<LanguagePair>(
    `/api/research/language-pairs/${languagePairId}`,
    "PATCH",
    payload,
  );
}

export async function listVocabulary(params: {
  language_pair_id: number;
  active?: boolean;
  search?: string;
  page?: number;
  page_size?: number;
}): Promise<VocabularyList> {
  const query = new URLSearchParams({
    language_pair_id: String(params.language_pair_id),
    page: String(params.page ?? 1),
    page_size: String(params.page_size ?? 25),
  });
  if (typeof params.active === "boolean") {
    query.set("active", String(params.active));
  }
  if (params.search) {
    query.set("search", params.search);
  }
  return getJson<VocabularyList>(`/api/research/vocabulary?${query}`);
}

export async function createVocabularyItem(payload: {
  language_pair_id: number;
  source_text: string;
  canonical_target_text: string;
}): Promise<VocabularyItem> {
  return sendJson<VocabularyItem>("/api/research/vocabulary", "POST", payload);
}

export async function updateVocabularyItem(
  vocabularyItemId: number,
  payload: {
    source_text?: string;
    canonical_target_text?: string;
    is_active?: boolean;
  },
): Promise<VocabularyItem> {
  return sendJson<VocabularyItem>(
    `/api/research/vocabulary/${vocabularyItemId}`,
    "PATCH",
    payload,
  );
}

export async function previewVocabularyImport(payload: {
  language_pair_id: number;
  file: File;
  duplicate_policy?: "skip" | "error";
}): Promise<ImportResult> {
  return submitImport({ ...payload, dry_run: true });
}

export async function executeVocabularyImport(payload: {
  language_pair_id: number;
  file: File;
  duplicate_policy?: "skip" | "error";
}): Promise<ImportResult> {
  return submitImport({ ...payload, dry_run: false });
}

async function submitImport(payload: {
  language_pair_id: number;
  file: File;
  dry_run: boolean;
  duplicate_policy?: "skip" | "error";
}): Promise<ImportResult> {
  const formData = new FormData();
  formData.set("language_pair_id", String(payload.language_pair_id));
  formData.set("dry_run", String(payload.dry_run));
  formData.set("duplicate_policy", payload.duplicate_policy ?? "skip");
  formData.set("file", payload.file);

  const response = await fetch(`${backendApiUrl()}/api/research/vocabulary/import`, {
    method: "POST",
    body: formData,
  });
  return parseResponse<ImportResult>(response);
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${backendApiUrl()}${path}`, {
    headers: {
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return parseResponse<T>(response);
}

async function sendJson<T>(
  path: string,
  method: "POST" | "PATCH",
  payload: unknown,
): Promise<T> {
  const response = await fetch(`${backendApiUrl()}${path}`, {
    method,
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  return parseResponse<T>(response);
}

async function parseResponse<T>(response: Response): Promise<T> {
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      data?.error?.message ?? `Request failed with status ${response.status}`;
    throw new Error(message);
  }
  return data as T;
}

function activeQuery(active?: boolean): string {
  return typeof active === "boolean" ? `?active=${active}` : "";
}
