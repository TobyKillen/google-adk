"""A2A protocol models, agent card, and Gemini Enterprise request handling."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentSkill,
    Part,
    Task,
    TaskState,
    TextPart,
    UnsupportedOperationError,
)
from a2a.utils import new_agent_parts_message, new_task
from a2a.utils.errors import ServerError
from a2ui.a2a import (
    get_a2ui_agent_extension,
    get_a2ui_datapart,
    to_a2a_parts,
    try_activate_a2ui_extension,
)
from a2ui.adk import A2uiInstruction
from a2ui.core.schema import ProtocolVersion
from google.adk.agents import Agent
from google.adk.runners import InMemoryRunner
from google.genai import types
from pydantic import ValidationError

from a2ui_agent.config import AppSettings
from a2ui_agent.logging_config import get_logger
from a2ui_agent.models import AgentStreamResult, RendererAction, RendererActionMessage
from a2ui_agent.processor import build_enterprise_processor
from a2ui_agent.prompts import AGENT_INSTRUCTION

logger = get_logger(__name__)

ENTERPRISE_A2UI_VERSION: Final[ProtocolVersion] = ProtocolVersion.V0_9
ENTERPRISE_CATALOG_ID: Final[str] = (
    "https://www.gstatic.com/vertexaisearch/a2ui/v0_9/"
    "gemini_enterprise_composite_catalog.json"
)


def build_agent_card(base_url: str) -> AgentCard:
    """Build the discoverable A2A card advertised to Gemini Enterprise."""

    extension = get_a2ui_agent_extension(
        ENTERPRISE_A2UI_VERSION,
        supported_catalog_ids=[ENTERPRISE_CATALOG_ID],
    )
    skill = AgentSkill(
        id="native_a2ui",
        name="Native interactive A2UI",
        description=(
            "Answers questions and renders native Gemini Enterprise forms, cards, "
            "lists, tables, and confirmations using A2UI v0.9."
        ),
        tags=["a2ui", "interactive-ui", "gemini-enterprise"],
        examples=[
            "Render a contact form",
            "Show an interactive confirmation card",
            "Present these results in a table",
        ],
    )
    return AgentCard(
        name="ADK Native A2UI Agent",
        description="Python ADK agent with native Gemini Enterprise A2UI support.",
        url=base_url.rstrip("/"),
        version="1.0.0",
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        capabilities=AgentCapabilities(streaming=True, extensions=[extension]),
        skills=[skill],
    )


def extract_renderer_action(parts: Sequence[Part] | None) -> RendererAction | None:
    """Return the first valid A2UI v0.9 renderer action in A2A parts."""

    for part in parts or []:
        data_part = get_a2ui_datapart(part)
        if data_part is None:
            continue
        try:
            message = RendererActionMessage.model_validate(data_part.data)
        except ValidationError as error:
            logger.warning("Ignoring invalid A2UI renderer action: %s", error)
            continue
        return message.action
    return None


def action_to_prompt(action: RendererAction) -> str:
    """Translate a structured renderer action into an explicit agent turn."""

    context = action.model_dump(by_alias=True, exclude_none=True)["context"]
    return (
        f"The user performed the A2UI action '{action.name}' with context "
        f"{context}. Respond to this interaction and update the existing surface "
        "when appropriate."
    )


class EnterpriseAgent:
    """Run text or catalog-validated A2UI turns through Google ADK."""

    def __init__(self, settings: AppSettings) -> None:
        """Create isolated text and A2UI runners for enterprise requests."""

        try:
            self.settings = settings
            self.processor = build_enterprise_processor()
            self.agent_card = build_agent_card(settings.agent_url)
            self._text_runner = self._build_runner(use_a2ui=False)
            self._a2ui_runner = self._build_runner(use_a2ui=True)
        except Exception:
            logger.exception("Failed to initialize the Gemini Enterprise agent")
            raise
        logger.info(
            "Initialized Gemini Enterprise agent with model %s",
            settings.a2ui_model,
        )

    def _build_runner(self, *, use_a2ui: bool) -> InMemoryRunner:
        """Construct an in-memory ADK runner for one response mode."""

        instruction: str | A2uiInstruction = AGENT_INSTRUCTION
        if use_a2ui:
            instruction = A2uiInstruction(
                AGENT_INSTRUCTION,
                a2ui_processor=self.processor,
            )
        agent = Agent(
            model=self.settings.a2ui_model,
            name="gemini_enterprise_a2ui_agent",
            description="Python ADK agent serving native A2UI over A2A.",
            instruction=instruction,
        )
        return InMemoryRunner(agent=agent, app_name="gemini_enterprise_a2ui")

    async def run(
        self,
        prompt: str,
        context_id: str,
        *,
        use_a2ui: bool,
    ) -> AgentStreamResult:
        """Execute one ADK turn and collect its non-reasoning response text."""

        runner = self._a2ui_runner if use_a2ui else self._text_runner
        try:
            session = await runner.session_service.get_session(
                app_name=runner.app_name,
                user_id="gemini-enterprise",
                session_id=context_id,
            )
            if session is None:
                await runner.session_service.create_session(
                    app_name=runner.app_name,
                    user_id="gemini-enterprise",
                    session_id=context_id,
                )
            chunks: list[str] = []
            message = types.Content(
                role="user",
                parts=[types.Part.from_text(text=prompt)],
            )
            async for event in runner.run_async(
                user_id="gemini-enterprise",
                session_id=context_id,
                new_message=message,
            ):
                if not event.content or not event.content.parts:
                    continue
                chunks.extend(
                    part.text
                    for part in event.content.parts
                    if part.text and not getattr(part, "thought", False)
                )
        except Exception:
            logger.exception("ADK execution failed for context %s", context_id)
            raise
        logger.info(
            "Completed enterprise turn for context %s using A2UI=%s",
            context_id,
            use_a2ui,
        )
        return AgentStreamResult(text="".join(chunks), context_id=context_id)


class A2UIAgentExecutor(AgentExecutor):
    """Bridge A2A requests, A2UI actions, and the enterprise ADK runner."""

    def __init__(self, agent: EnterpriseAgent) -> None:
        """Store the enterprise agent used to execute requests."""

        self.agent = agent

    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:
        """Execute an A2A request and publish its final task response."""

        try:
            active_version = try_activate_a2ui_extension(context, self.agent.agent_card)
            action = extract_renderer_action(
                context.message.parts if context.message else None
            )
            prompt = action_to_prompt(action) if action else context.get_user_input()
            task = context.current_task or new_task(context.message)
            if context.current_task is None:
                await event_queue.enqueue_event(task)

            result = await self.agent.run(
                prompt,
                task.context_id,
                use_a2ui=active_version is not None,
            )
            parts = self._response_parts(
                result.text, use_a2ui=active_version is not None
            )
            updater = TaskUpdater(event_queue, task.id, task.context_id)
            await updater.update_status(
                TaskState.completed,
                new_agent_parts_message(parts, task.context_id, task.id),
                final=True,
            )
            logger.info(
                "Completed A2A task %s with A2UI=%s",
                task.id,
                active_version is not None,
            )
        except Exception:
            logger.exception("A2A request execution failed")
            raise

    def _response_parts(self, response: str, *, use_a2ui: bool) -> list[Part]:
        """Convert an ADK response into negotiated A2A parts."""

        if use_a2ui:
            try:
                parsed = self.agent.processor.parse_response(response)
                parts = to_a2a_parts(parsed, ENTERPRISE_A2UI_VERSION)
                if parts:
                    return parts
            except (TypeError, ValueError) as error:
                logger.warning("Invalid enterprise A2UI response: %s", error)
                return [
                    Part(
                        root=TextPart(
                            text="I could not render that interface. Please try again."
                        )
                    )
                ]
        return [Part(root=TextPart(text=response or "OK."))]

    async def cancel(
        self,
        request: RequestContext,
        event_queue: EventQueue,
    ) -> Task | None:
        """Reject cancellation because requests complete in a single turn."""

        del request, event_queue
        raise ServerError(error=UnsupportedOperationError())
