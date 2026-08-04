from pydantic import BaseModel, ConfigDict


class LanguageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    language_code: str
    display_name: str
    native_name: str
    is_active: bool


class LanguageSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    language_code: str
    display_name: str
    native_name: str


class LanguagePairResponse(BaseModel):
    id: int
    source_language: LanguageSummary
    target_language: LanguageSummary
    display_name: str
    is_active: bool
    available_vocabulary_count: int


class ApiErrorDetail(BaseModel):
    code: str
    message: str


class ApiErrorResponse(BaseModel):
    error: ApiErrorDetail
