from __future__ import annotations

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-backed application settings.

    Keep secrets out of code and source control. In production these should be set
    in Railway/Render environment variables.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    spark_mock_mode: bool = Field(False, alias="SPARK_MOCK_MODE")
    spark_api_key: SecretStr | None = Field(None, alias="SPARK_API_KEY")
    spark_api_secret: SecretStr | None = Field(None, alias="SPARK_API_SECRET")
    spark_api_base_url: str = Field("https://sparkapi.com", alias="SPARK_API_BASE_URL")
    spark_api_version: str = Field("v1", alias="SPARK_API_VERSION")
    spark_timeout_seconds: float = Field(20.0, alias="SPARK_TIMEOUT_SECONDS", gt=0)

    # Set this for public deployments. When empty, auth is disabled for local dev.
    mcp_auth_token: SecretStr | None = Field(None, alias="MCP_AUTH_TOKEN")

    # Comma-separated list, e.g. "https://claude.ai,https://example.com".
    cors_allow_origins: str = Field("", alias="CORS_ALLOW_ORIGINS")

    @property
    def api_key(self) -> str:
        if self.spark_api_key is None:
            raise RuntimeError("SPARK_API_KEY is required when SPARK_MOCK_MODE=false")
        return self.spark_api_key.get_secret_value()

    @property
    def api_secret(self) -> str:
        if self.spark_api_secret is None:
            raise RuntimeError("SPARK_API_SECRET is required when SPARK_MOCK_MODE=false")
        return self.spark_api_secret.get_secret_value()

    @property
    def base_url(self) -> str:
        return str(self.spark_api_base_url).rstrip("/")

    @property
    def api_version(self) -> str:
        return self.spark_api_version.strip("/")

    @property
    def bearer_token(self) -> str | None:
        if self.mcp_auth_token is None:
            return None
        value = self.mcp_auth_token.get_secret_value().strip()
        return value or None

    @property
    def has_spark_credentials(self) -> bool:
        return bool(self.spark_api_key and self.spark_api_secret)

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allow_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
