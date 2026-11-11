"""Configure official A2UI processors and parse model responses."""

from pathlib import Path
from typing import Final

from a2ui.core.basic_catalog import BasicCatalog
from a2ui.core.schema import ProtocolVersion
from a2ui.inference_formats.direct_json import DirectJsonFormatFactory
from a2ui.parser import A2uiPart, TextPart
from a2ui.processor import A2uiGenerator, A2uiRequestProcessor, CatalogConfig
from pydantic import BaseModel, TypeAdapter

from a2ui_agent.logging_config import get_logger
from a2ui_agent.models import A2UIMessage, ParsedA2UIResponse

logger = get_logger(__name__)

MESSAGE_ADAPTER: Final[TypeAdapter[A2UIMessage]] = TypeAdapter(A2UIMessage)
GEMINI_ENTERPRISE_CATALOG: Final[Path] = (
    Path(__file__).parent / "catalogs" / "gemini_enterprise_v0_9.json"
)

# ADK Web 2.14 embeds the A2UI v0.8 Angular renderer.
a2ui_processor = A2uiRequestProcessor(
    [BasicCatalog(ProtocolVersion.V0_8)],
    format_factory=DirectJsonFormatFactory(),
)


def build_enterprise_processor() -> A2uiRequestProcessor:
    """Build a v0.9 processor using Gemini Enterprise's official catalog."""

    try:
        config = CatalogConfig.from_path(
            catalog_path=str(GEMINI_ENTERPRISE_CATALOG),
            protocol_version=ProtocolVersion.V0_9,
        )
        generator = A2uiGenerator(
            [config],
            inference_format_factory=DirectJsonFormatFactory(),
        )
        catalog_ids = [
            catalog.transformed_catalog.catalog_id for catalog in generator.catalogs
        ]
        processor = generator.create_processor(
            {"v0.9": {"supportedCatalogIds": catalog_ids}}
        )
    except (OSError, TypeError, ValueError):
        logger.exception(
            "Failed to load Gemini Enterprise catalog from %s",
            GEMINI_ENTERPRISE_CATALOG,
        )
        raise
    logger.info("Loaded Gemini Enterprise A2UI catalog: %s", catalog_ids[0])
    return processor


def message_to_dict(message: BaseModel | A2UIMessage) -> A2UIMessage:
    """Convert an SDK message model into a validated JSON dictionary."""

    value = (
        message.model_dump(by_alias=True, exclude_none=True)
        if isinstance(message, BaseModel)
        else message
    )
    return MESSAGE_ADAPTER.validate_python(value)


def parse_a2ui_response(text: str) -> ParsedA2UIResponse:
    """Parse and validate one model response with the official A2UI SDK."""

    plain_text: list[str] = []
    messages: list[A2UIMessage] = []
    for part in a2ui_processor.parse_response(text):
        if isinstance(part, A2uiPart):
            messages.extend(message_to_dict(message) for message in part.a2ui)
        elif isinstance(part, TextPart) and part.text.strip():
            plain_text.append(part.text.strip())
    return ParsedA2UIResponse(text_parts=plain_text, messages=messages)
