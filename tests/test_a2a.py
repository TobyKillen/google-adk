"""Tests for Gemini Enterprise A2A and A2UI protocol integration."""

from types import SimpleNamespace

from a2a.types import DataPart, Part, TextPart
from a2ui.a2a import get_a2ui_datapart

from a2ui_agent.a2a import (
    ENTERPRISE_A2UI_VERSION,
    ENTERPRISE_CATALOG_ID,
    A2UIAgentExecutor,
    action_to_prompt,
    build_agent_card,
    extract_renderer_action,
)
from a2ui_agent.models import RendererAction
from a2ui_agent.processor import build_enterprise_processor


def test_agent_card_advertises_enterprise_a2ui() -> None:
    """The A2A card advertises v0.9 and the Gemini Enterprise catalog."""

    card = build_agent_card("https://agent.example/")
    extension = card.capabilities.extensions[0]

    assert card.url == "https://agent.example"
    assert extension.uri.endswith("/v0.9")
    assert extension.params == {"supportedCatalogIds": [ENTERPRISE_CATALOG_ID]}
    assert card.capabilities.streaming is True


def test_extract_renderer_action_validates_pydantic_envelope() -> None:
    """A valid v0.9 DataPart becomes a typed renderer action."""

    part = Part(
        root=DataPart(
            data={
                "version": "v0.9",
                "action": {
                    "name": "submit_contact",
                    "surfaceId": "contact",
                    "context": {"name": "Ada"},
                },
            },
            metadata={"mimeType": "application/json+a2ui"},
        )
    )

    action = extract_renderer_action([part])

    assert isinstance(action, RendererAction)
    assert action.name == "submit_contact"
    assert action.surface_id == "contact"
    assert action.context == {"name": "Ada"}


def test_extract_renderer_action_ignores_text_and_invalid_versions() -> None:
    """Non-A2UI parts and unsupported action envelopes are ignored."""

    parts = [
        Part(root=TextPart(text="hello")),
        Part(
            root=DataPart(
                data={"version": "v0.8", "action": {"name": "unsupported"}},
                metadata={"mimeType": "application/json+a2ui"},
            )
        ),
    ]

    assert extract_renderer_action(parts) is None


def test_action_to_prompt_preserves_structured_context() -> None:
    """Renderer action data is represented explicitly in the next agent turn."""

    prompt = action_to_prompt(
        RendererAction(name="submit", context={"department": "Engineering"})
    )

    assert "submit" in prompt
    assert "Engineering" in prompt
    assert "update the existing surface" in prompt


def test_executor_converts_valid_v09_response_to_a2a_datapart() -> None:
    """Catalog-validated output uses the official A2UI A2A MIME envelope."""

    processor = build_enterprise_processor()
    fake_agent = SimpleNamespace(processor=processor)
    executor = A2UIAgentExecutor(fake_agent)  # type: ignore[arg-type]
    response = (
        '<a2ui-json>[{"version":"v0.9","createSurface":'
        f'{{"surfaceId":"demo","catalogId":"{ENTERPRISE_CATALOG_ID}"}}}}]'
        "</a2ui-json>"
    )

    parts = executor._response_parts(response, use_a2ui=True)
    data_part = get_a2ui_datapart(parts[0])

    assert data_part is not None
    assert data_part.metadata == {"mimeType": "application/json+a2ui"}
    assert data_part.data["version"] == "v0.9"
    assert ENTERPRISE_A2UI_VERSION.value == "v0.9"


def test_executor_falls_back_to_text_without_negotiated_a2ui() -> None:
    """Clients that do not request A2UI receive ordinary A2A text."""

    fake_agent = SimpleNamespace(processor=build_enterprise_processor())
    executor = A2UIAgentExecutor(fake_agent)  # type: ignore[arg-type]

    parts = executor._response_parts("Plain answer", use_a2ui=False)

    assert isinstance(parts[0].root, TextPart)
    assert parts[0].root.text == "Plain answer"


def test_executor_safely_handles_invalid_a2ui() -> None:
    """Invalid model UI output becomes a safe text response."""

    fake_agent = SimpleNamespace(processor=build_enterprise_processor())
    executor = A2UIAgentExecutor(fake_agent)  # type: ignore[arg-type]

    parts = executor._response_parts(
        "<a2ui-json>not valid JSON</a2ui-json>", use_a2ui=True
    )

    assert isinstance(parts[0].root, TextPart)
    assert "could not render" in parts[0].root.text
