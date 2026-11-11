"""Typed configuration for local ADK and Gemini Enterprise deployments."""

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from a2ui_agent.logging_config import get_logger

logger = get_logger(__name__)


class AppSettings(BaseSettings):
    """Environment-backed settings for the Python ADK agent."""

    google_api_key: SecretStr | None = Field(
        default=None,
        description="Gemini API key used by Google ADK.",
    )
    a2ui_model: str = Field(
        default="gemini-3.5-flash-lite",
        min_length=1,
        description="Gemini model used to generate conversational and A2UI responses.",
    )
    google_genai_use_vertexai: bool = Field(
        default=False,
        description="Use Vertex AI credentials instead of an API key.",
    )
    google_cloud_project: str | None = Field(
        default=None,
        description="Google Cloud project used by Vertex AI.",
    )
    google_cloud_location: str = Field(
        default="global",
        min_length=1,
        description="Google Cloud location used by Vertex AI.",
    )
    a2a_host: str = Field(
        default="0.0.0.0",
        min_length=1,
        description="Network interface used by the A2A server.",
    )
    a2a_port: int = Field(
        default=8080,
        ge=1,
        le=65535,
        validation_alias=AliasChoices("A2A_PORT", "PORT"),
        description="TCP port used by the A2A server.",
    )
    agent_url: str = Field(
        default="http://localhost:8080",
        min_length=1,
        description="Public URL advertised by the A2A agent card.",
    )
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO",
        description="Minimum application log severity.",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_credentials(self) -> "AppSettings":
        """Require credentials appropriate for the selected Gemini backend."""

        if self.google_genai_use_vertexai:
            if not self.google_cloud_project:
                raise ValueError(
                    "GOOGLE_CLOUD_PROJECT is required when Vertex AI is enabled."
                )
        elif self.google_api_key is None:
            raise ValueError("GOOGLE_API_KEY is required when Vertex AI is disabled.")
        return self


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    """Return the validated process-wide application settings."""

    try:
        return AppSettings()
    except Exception:
        logger.exception("Application configuration validation failed")
        raise
