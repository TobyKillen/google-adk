"""Tests for official A2UI response parsing."""

from pathlib import Path

import pytest

import a2ui_agent.processor as processor_module
from a2ui_agent.models import ParsedA2UIResponse
from a2ui_agent.processor import (
    GEMINI_ENTERPRISE_CATALOG,
    build_enterprise_processor,
    parse_a2ui_response,
)


def test_parse_mixed_text_and_a2ui_response() -> None:
    """Text and validated A2UI blocks are separated into typed fields."""

    parsed = parse_a2ui_response(
        "Before\n<a2ui-json>"
        '[{"beginRendering":{"surfaceId":"demo","root":"root"}}]'
        "</a2ui-json>\nAfter"
    )

    assert isinstance(parsed, ParsedA2UIResponse)
    assert parsed.text_parts == ["Before", "After"]
    assert parsed.messages == [
        {
            "version": "v0.8",
            "beginRendering": {"surfaceId": "demo", "root": "root"},
        }
    ]


def test_parse_plain_text_response() -> None:
    """Ordinary conversational responses remain plain text."""

    parsed = parse_a2ui_response("A normal answer.")

    assert parsed.text_parts == ["A normal answer."]
    assert parsed.messages == []


def test_enterprise_processor_loads_official_catalog() -> None:
    """The enterprise processor validates against the bundled official catalog."""

    processor = build_enterprise_processor()

    assert GEMINI_ENTERPRISE_CATALOG.is_file()
    assert [catalog.catalog_id for catalog in processor.active_catalogs] == [
        "https://www.gstatic.com/vertexaisearch/a2ui/v0_9/"
        "gemini_enterprise_composite_catalog.json"
    ]


def test_enterprise_processor_logs_missing_catalog(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Catalog filesystem failures are logged and propagated."""

    monkeypatch.setattr(
        processor_module,
        "GEMINI_ENTERPRISE_CATALOG",
        Path("/catalog/does-not-exist.json"),
    )

    with pytest.raises((OSError, ValueError)):
        build_enterprise_processor()

    assert "Failed to load Gemini Enterprise catalog" in caplog.text
