"""Tests for ADK Web A2UI transport encoding."""

import pytest
from google.genai import types
from pydantic import ValidationError

from a2ui_agent.transport import unwrap_adk_web_part, wrap_for_adk_web


def test_transport_round_trip_strips_legacy_version() -> None:
    """The ADK Web v0.8 payload omits the SDK-only version discriminator."""

    part = wrap_for_adk_web(
        {
            "version": "v0.8",
            "beginRendering": {"surfaceId": "demo", "root": "root"},
        }
    )

    assert unwrap_adk_web_part(part) == [
        {"beginRendering": {"surfaceId": "demo", "root": "root"}}
    ]


def test_transport_rejects_non_a2ui_inline_data() -> None:
    """Unrelated inline data is ignored rather than exposed as A2UI."""

    part = types.Part(
        inline_data=types.Blob(data=b"not an A2UI envelope", mime_type="text/plain")
    )

    assert unwrap_adk_web_part(part) == []


def test_transport_rejects_envelope_without_protocol_message() -> None:
    """A structurally valid envelope must still contain an A2UI message key."""

    part = wrap_for_adk_web({"unrelated": True})

    assert unwrap_adk_web_part(part) == []


def test_transport_logs_and_rejects_non_json_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Outbound values outside the JSON domain fail with a logged error."""

    with pytest.raises(ValidationError):
        wrap_for_adk_web({"createSurface": object()})  # type: ignore[dict-item]

    assert "Failed to encode an ADK Web A2UI message" in caplog.text
