from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    gemini_api_key: str
    anthropic_api_key: str
    gemini_model: str = "gemini-flash-latest"
    anthropic_model: str = "claude-sonnet-4-5-20250929"
    backend_cors_origins: str = "http://localhost:3000"

    # Review limits over a rolling 24 hours.
    rate_limit_per_visitor: int = 5
    rate_limit_total: int = 50
    # Header holding the visitor's address, set by the hosting proxy.
    client_ip_header: str = "cf-connecting-ip"

    max_upload_mb: int = 10
    max_pdf_pages: int = 40

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,
    )

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.backend_cors_origins.split(",") if origin.strip()]


settings = Settings()
