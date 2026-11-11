"""Tests for the Google ADK after-model callback."""

import pytest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

import a2ui_agent.callbacks as callbacks_module
from a2ui_agent.callbacks import a2ui_callback
from a2ui_agent.transport import unwrap_adk_web_part


def test_callback_leaves_plain_text_unchanged() -> None:
    """The callback returns None when a model response has no A2UI block."""

    response = LlmResponse(
        content=types.Content(
            role="model", parts=[types.Part.from_text(text="Plain answer")]
        )
    )

    assert a2ui_callback(object(), response) is None  # type: ignore[arg-type]


def test_callback_ignores_response_without_content() -> None:
    """A response without model content cannot contain A2UI output."""

    assert a2ui_callback(object(), LlmResponse()) is None  # type: ignore[arg-type]


def test_callback_ignores_content_without_parts() -> None:
    """Empty model content is left untouched."""

    response = LlmResponse(content=types.Content(role="model", parts=[]))

    assert a2ui_callback(object(), response) is None  # type: ignore[arg-type]


def test_callback_converts_a2ui_to_inline_parts() -> None:
    """Validated A2UI output becomes a renderer-compatible inline part."""

    response = LlmResponse(
        content=types.Content(
            role="model",
            parts=[
                types.Part.from_text(
                    text=(
                        "Card follows.\n<a2ui-json>"
                        '[{"beginRendering":{"surfaceId":"demo","root":"root"}}]'
                        "</a2ui-json>"
                    )
                )
            ],
        )
    )

    converted = a2ui_callback(object(), response)  # type: ignore[arg-type]

    assert converted is not None
    assert converted.content is not None
    assert converted.content.parts[0].text == "Card follows."
    assert unwrap_adk_web_part(converted.content.parts[1]) == [
        {"beginRendering": {"surfaceId": "demo", "root": "root"}}
    ]


def test_callback_logs_transport_encoding_failure(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A transport failure is logged and safely leaves the response unchanged."""

    response = LlmResponse(
        content=types.Content(
            role="model",
            parts=[
                types.Part.from_text(
                    text=(
                        "<a2ui-json>"
                        '[{"beginRendering":{"surfaceId":"demo","root":"root"}}]'
                        "</a2ui-json>"
                    )
                )
            ],
        )
    )

    def fail_encoding(_: object) -> None:
        """Raise the deterministic transport error used by this test."""

        raise ValueError("encoding failed")

    monkeypatch.setattr(callbacks_module, "wrap_for_adk_web", fail_encoding)

    assert a2ui_callback(object(), response) is None  # type: ignore[arg-type]
    assert "Failed to encode validated A2UI output" in caplog.text
