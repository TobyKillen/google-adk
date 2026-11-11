"""ASGI application and CLI entry point for the Gemini Enterprise A2A agent."""

import uvicorn
from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from starlette.applications import Starlette

from a2ui_agent.a2a import A2UIAgentExecutor, EnterpriseAgent
from a2ui_agent.config import AppSettings, get_settings
from a2ui_agent.logging_config import configure_logging, get_logger

logger = get_logger(__name__)


def create_app(
    settings: AppSettings | None = None,
    agent: EnterpriseAgent | None = None,
) -> Starlette:
    """Create the A2A ASGI app with in-memory task and session storage."""

    try:
        resolved_settings = settings or get_settings()
        resolved_agent = agent or EnterpriseAgent(resolved_settings)
        handler = DefaultRequestHandler(
            agent_executor=A2UIAgentExecutor(resolved_agent),
            task_store=InMemoryTaskStore(),
        )
        app = A2AStarletteApplication(
            agent_card=resolved_agent.agent_card,
            http_handler=handler,
        ).build()
    except Exception:
        logger.exception("Failed to create the A2A ASGI application")
        raise
    logger.info("Created A2A ASGI application for %s", resolved_agent.agent_card.url)
    return app


def main() -> None:
    """Run the A2A server using validated environment configuration."""

    settings = get_settings()
    configure_logging(settings.log_level)
    try:
        logger.info(
            "Starting A2A server on %s:%d",
            settings.a2a_host,
            settings.a2a_port,
        )
        uvicorn.run(
            create_app(settings),
            host=settings.a2a_host,
            port=settings.a2a_port,
        )
    except Exception:
        logger.exception("A2A server terminated unexpectedly")
        raise


if __name__ == "__main__":
    main()
