export type LanguagePairRecord = {
  id: string;
  source_language_code: string;
  source_language_display_name: string;
  target_language_code: string;
  target_language_display_name: string;
  display_name: string;
  available_vocabulary_count: number;
  is_active: boolean;
};

const mockLanguagePairs: LanguagePairRecord[] = [
  {
    id: "lp_ko_en",
    source_language_code: "ko",
    source_language_display_name: "Korean",
    target_language_code: "en",
    target_language_display_name: "English",
    display_name: "Korean to English",
    available_vocabulary_count: 160,
    is_active: true,
  },
  {
    id: "lp_de_en",
    source_language_code: "de",
    source_language_display_name: "German",
    target_language_code: "en",
    target_language_display_name: "English",
    display_name: "German to English",
    available_vocabulary_count: 88,
    is_active: true,
  },
  {
    id: "lp_fr_en",
    source_language_code: "fr",
    source_language_display_name: "French",
    target_language_code: "en",
    target_language_display_name: "English",
    display_name: "French to English",
    available_vocabulary_count: 72,
    is_active: true,
  },
  {
    id: "lp_zh_en",
    source_language_code: "zh-Hans",
    source_language_display_name: "Simplified Chinese",
    target_language_code: "en",
    target_language_display_name: "English",
    display_name: "Simplified Chinese to English",
    available_vocabulary_count: 120,
    is_active: true,
  },
  {
    id: "lp_es_en",
    source_language_code: "es",
    source_language_display_name: "Spanish",
    target_language_code: "en",
    target_language_display_name: "English",
    display_name: "Spanish to English",
    available_vocabulary_count: 42,
    is_active: true,
  },
];

export async function getLanguagePairs(): Promise<LanguagePairRecord[]> {
  await new Promise((resolve) => setTimeout(resolve, 10));
  return mockLanguagePairs.filter((pair) => pair.is_active);
}
