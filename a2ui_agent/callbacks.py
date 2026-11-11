"""Google ADK callbacks that translate model output into native A2UI parts."""

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import ValidationError

from a2ui_agent.logging_config import get_logger
from a2ui_agent.processor import parse_a2ui_response
from a2ui_agent.transport import wrap_for_adk_web

logger = get_logger(__name__)


def a2ui_callback(
    callback_context: CallbackContext,
    llm_response: LlmResponse,
) -> LlmResponse | None:
    """Replace validated A2UI blocks with native ADK Web inline parts."""

    del callback_context
    if not llm_response.content or not llm_response.content.parts:
        return None

    response_text = "".join(part.text or "" for part in llm_response.content.parts)
    if not response_text:
        return None
    try:
        parsed = parse_a2ui_response(response_text)
    except (ValueError, TypeError, ValidationError) as error:
        logger.warning("Ignoring invalid A2UI model output: %s", error)
        return None
    if not parsed.messages:
        return None

    try:
        parts: list[types.Part] = [
            types.Part.from_text(text=text) for text in parsed.text_parts
        ]
        parts.extend(wrap_for_adk_web(message) for message in parsed.messages)
    except (TypeError, ValueError, ValidationError) as error:
        logger.error("Failed to encode validated A2UI output: %s", error)
        return None
    logger.info("Converted %d A2UI messages for ADK Web", len(parsed.messages))
    return LlmResponse(
        content=types.Content(role="model", parts=parts),
        custom_metadata={"a2a:response": "true"},
    )
