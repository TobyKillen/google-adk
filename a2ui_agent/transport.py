"""Encode and decode native A2UI inline parts for ADK Web."""

from typing import Final

from google.genai import types
from pydantic import ValidationError

from a2ui_agent.logging_config import get_logger
from a2ui_agent.models import A2UIMessage, A2UITransportEnvelope

logger = get_logger(__name__)

A2UI_KEYS: Final[frozenset[str]] = frozenset(
    {
        "beginRendering",
        "surfaceUpdate",
        "dataModelUpdate",
        "deleteSurface",
        "createSurface",
        "updateComponents",
        "updateDataModel",
    }
)
OPEN_TAG: Final[str] = "<a2a_datapart_json>"
CLOSE_TAG: Final[str] = "</a2a_datapart_json>"


def wrap_for_adk_web(message: A2UIMessage) -> types.Part:
    """Encode one validated message for ADK Web's native renderer."""

    # ADK Web 2.14's strict v0.8 schema predates the SDK's normalized
    # top-level version field. Validation has already happened upstream.
    browser_message = dict(message)
    if browser_message.get("version") == "v0.8":
        browser_message.pop("version")

    try:
        envelope = A2UITransportEnvelope(data=browser_message)
        data = (
            OPEN_TAG.encode()
            + envelope.model_dump_json(by_alias=True, exclude_none=True).encode()
            + CLOSE_TAG.encode()
        )
    except (TypeError, ValueError, ValidationError):
        logger.exception("Failed to encode an ADK Web A2UI message")
        raise
    return types.Part(inline_data=types.Blob(data=data, mime_type="text/plain"))


def unwrap_adk_web_part(part: types.Part) -> list[A2UIMessage]:
    """Recover a validated A2UI message from an ADK Web inline-data part."""

    if not part.inline_data or not part.inline_data.data:
        return []
    raw = part.inline_data.data
    if isinstance(raw, str):
        raw = raw.encode()
    try:
        text = raw.decode("utf-8")
        start = text.index(OPEN_TAG) + len(OPEN_TAG)
        end = text.index(CLOSE_TAG, start)
        envelope = A2UITransportEnvelope.model_validate_json(text[start:end])
        return [envelope.data] if A2UI_KEYS.intersection(envelope.data) else []
    except (UnicodeDecodeError, ValueError, ValidationError) as error:
        logger.debug("Ignored invalid ADK Web A2UI inline part: %s", error)
        return []
