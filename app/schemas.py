from pydantic import BaseModel, Field, HttpUrl, field_validator

RESERVED_CODES = {"api", "docs", "redoc", "openapi", "health", "static"}


class LinkCreate(BaseModel):
    model_config = {"json_schema_extra": {"examples": [{"url": "https://www.google.com"}]}}

    url: HttpUrl  # only http/https, max 2083 chars
    custom_code: str | None = Field(
        default=None,
        pattern=r"^[A-Za-z0-9_-]{3,32}$",
        description="Optional alias: 3-32 chars, letters, digits, '-' or '_'",
    )

    @field_validator("custom_code")
    @classmethod
    def not_reserved(cls, v: str | None) -> str | None:
        if v is not None and v.lower() in RESERVED_CODES:
            raise ValueError(f"'{v}' is a reserved name")
        return v


class LinkOut(BaseModel):
    short_code: str
    short_url: str
    original_url: str
    created_at: str


class LinkStats(BaseModel):
    short_code: str
    original_url: str
    created_at: str
    total_clicks: int
    last_accessed_at: str | None
    recent_visits: list[str]
