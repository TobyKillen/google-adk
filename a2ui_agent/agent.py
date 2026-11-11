"""Define the Google ADK root agent and its A2UI instruction."""

from a2ui.adk import A2uiInstruction
from google.adk.agents import Agent

from a2ui_agent.callbacks import a2ui_callback
from a2ui_agent.config import get_settings
from a2ui_agent.logging_config import get_logger
from a2ui_agent.processor import a2ui_processor
from a2ui_agent.prompts import AGENT_INSTRUCTION

logger = get_logger(__name__)

try:
    settings = get_settings()
    root_agent: Agent = Agent(
        model=settings.a2ui_model,
        name="a2ui_agent",
        description="Google ADK assistant rendering native A2UI in ADK Web.",
        instruction=A2uiInstruction(
            AGENT_INSTRUCTION,
            a2ui_processor=a2ui_processor,
        ),
        after_model_callback=a2ui_callback,
    )
except Exception:
    logger.exception("Failed to initialize the local ADK Web agent")
    raise

logger.info("Initialized local ADK Web agent with model %s", settings.a2ui_model)
