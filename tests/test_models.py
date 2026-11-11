"""Tests for Pydantic A2UI domain models."""

import pytest
from pydantic import ValidationError

from a2ui_agent.models import (
    A2UITransportEnvelope,
    ParsedA2UIResponse,
    RendererActionMessage,
)


def test_transport_envelope_serializes_wire_aliases() -> None:
    """The transport model emits ADK Web's expected MIME alias."""

    envelope = A2UITransportEnvelope(
        data={"beginRendering": {"surfaceId": "surface", "root": "root"}}
    )

    payload = envelope.model_dump(by_alias=True)

    assert payload["metadata"] == {"mimeType": "application/json+a2ui"}


def test_transport_envelope_rejects_wrong_mime_type() -> None:
    """Unexpected transport MIME types fail Pydantic validation."""

    with pytest.raises(ValidationError):
        A2UITransportEnvelope.model_validate(
            {"kind": "data", "metadata": {"mimeType": "text/plain"}, "data": {}}
        )


def test_parsed_response_uses_independent_default_lists() -> None:
    """Default response collections are not shared between model instances."""

    first = ParsedA2UIResponse()
    second = ParsedA2UIResponse()
    first.text_parts.append("hello")

    assert second.text_parts == []


def test_renderer_action_uses_wire_aliases() -> None:
    """Renderer actions accept protocol names and expose typed Python fields."""

    message = RendererActionMessage.model_validate(
        {
            "version": "v0.9",
            "action": {
                "name": "submit",
                "sourceComponentId": "button",
                "surfaceId": "form",
            },
        }
    )

    assert message.action.source_component_id == "button"
    assert message.action.surface_id == "form"


def test_renderer_action_rejects_wrong_protocol_version() -> None:
    """Enterprise actions must use the negotiated A2UI v0.9 envelope."""

    with pytest.raises(ValidationError):
        RendererActionMessage.model_validate(
            {"version": "v0.8", "action": {"name": "submit"}}
        )
