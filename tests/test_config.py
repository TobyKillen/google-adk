"""Tests for typed environment configuration."""

import pytest
from pydantic import SecretStr, ValidationError

import a2ui_agent.config as config_module
from a2ui_agent.config import AppSettings


def test_settings_load_environment_with_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """Environment variables populate validated fields and hide secrets."""

    monkeypatch.setenv("GOOGLE_API_KEY", "test-secret")
    monkeypatch.setenv("A2UI_MODEL", "gemini-test")

    settings = AppSettings(_env_file=None)

    assert isinstance(settings.google_api_key, SecretStr)
    assert settings.google_api_key.get_secret_value() == "test-secret"
    assert str(settings.google_api_key) == "**********"
    assert settings.a2ui_model == "gemini-test"


def test_settings_require_google_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Configuration fails early when the Gemini API key is absent."""

    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    with pytest.raises(ValidationError):
        AppSettings(_env_file=None)


def test_vertex_settings_require_project_not_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vertex AI authentication requires a project and permits no API key."""

    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "true")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "enterprise-project")

    settings = AppSettings(_env_file=None)

    assert settings.google_api_key is None
    assert settings.google_genai_use_vertexai is True
    assert settings.google_cloud_project == "enterprise-project"


def test_vertex_settings_reject_missing_project(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vertex AI configuration fails early without a Cloud project."""

    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "true")

    with pytest.raises(ValidationError, match="GOOGLE_CLOUD_PROJECT"):
        AppSettings(_env_file=None)


def test_get_settings_logs_validation_failure(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Cached configuration logs validation failures before propagating them."""

    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "false")
    monkeypatch.chdir("/")
    config_module.get_settings.cache_clear()

    with pytest.raises(ValidationError):
        config_module.get_settings()

    assert "configuration validation failed" in caplog.text
    config_module.get_settings.cache_clear()
