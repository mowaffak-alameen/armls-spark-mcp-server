from typing import Any

import pytest

from armls_mcp.config import Settings


def make_settings(**kwargs: Any) -> Settings:
    return Settings(**kwargs)


def test_mock_mode_does_not_require_spark_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SPARK_API_KEY", raising=False)
    monkeypatch.delenv("SPARK_API_SECRET", raising=False)
    settings = make_settings(_env_file=None, SPARK_MOCK_MODE=True)
    assert settings.spark_mock_mode is True
    assert settings.has_spark_credentials is False


def test_live_credential_properties_fail_clearly_when_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SPARK_API_KEY", raising=False)
    monkeypatch.delenv("SPARK_API_SECRET", raising=False)
    settings = make_settings(_env_file=None, SPARK_MOCK_MODE=False)
    with pytest.raises(RuntimeError, match="SPARK_API_KEY"):
        _ = settings.api_key
    with pytest.raises(RuntimeError, match="SPARK_API_SECRET"):
        _ = settings.api_secret


def test_bearer_token_and_cors_are_normalized() -> None:
    settings = make_settings(
        _env_file=None,
        SPARK_MOCK_MODE=True,
        MCP_AUTH_TOKEN="  demo-token  ",
        CORS_ALLOW_ORIGINS="https://claude.ai, https://example.com,",
    )
    assert settings.bearer_token == "demo-token"
    assert settings.cors_origins == ["https://claude.ai", "https://example.com"]
