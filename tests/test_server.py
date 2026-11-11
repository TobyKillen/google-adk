"""ASGI contract tests for the Gemini Enterprise A2A service."""

import asyncio
from typing import Any

import httpx
import pytest

import a2ui_agent.server as server_module
from a2ui_agent.a2a import ENTERPRISE_CATALOG_ID, build_agent_card
from a2ui_agent.config import AppSettings
from a2ui_agent.models import AgentStreamResult
from a2ui_agent.processor import build_enterprise_processor
from a2ui_agent.server import create_app


def request_app(
    app: Any,
    method: str,
    path: str,
    **kwargs: Any,
) -> httpx.Response:
    """Send one request to an ASGI app without opening a network socket."""

    async def send() -> httpx.Response:
        """Execute the request using HTTPX's asynchronous ASGI transport."""

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(send())


class FakeEnterpriseAgent:
    """Deterministic enterprise agent used by HTTP contract tests."""

    def __init__(self) -> None:
        """Provide the same card and processor as the production agent."""

        self.agent_card = build_agent_card("http://testserver")
        self.processor = build_enterprise_processor()
        self.calls: list[dict[str, Any]] = []

    async def run(
        self,
        prompt: str,
        context_id: str,
        *,
        use_a2ui: bool,
    ) -> AgentStreamResult:
        """Return a valid surface without calling Gemini."""

        self.calls.append(
            {"prompt": prompt, "context_id": context_id, "use_a2ui": use_a2ui}
        )
        if not use_a2ui:
            return AgentStreamResult(text="Plain response", context_id=context_id)
        text = (
            '<a2ui-json>[{"version":"v0.9","createSurface":'
            f'{{"surfaceId":"demo","catalogId":"{ENTERPRISE_CATALOG_ID}"}}}}]'
            "</a2ui-json>"
        )
        return AgentStreamResult(text=text, context_id=context_id)


def test_agent_card_endpoint_exposes_a2ui_extension() -> None:
    """The standard discovery endpoint returns the enterprise agent card."""

    agent = FakeEnterpriseAgent()
    settings = AppSettings(_env_file=None, google_api_key="test-key")
    app = create_app(settings, agent=agent)  # type: ignore[arg-type]

    response = request_app(app, "GET", "/.well-known/agent-card.json")

    assert response.status_code == 200
    payload = response.json()
    assert payload["capabilities"]["extensions"][0]["uri"].endswith("/v0.9")
    assert payload["capabilities"]["extensions"][0]["params"] == {
        "supportedCatalogIds": [ENTERPRISE_CATALOG_ID]
    }


def test_jsonrpc_message_send_returns_native_a2ui_part() -> None:
    """A negotiated JSON-RPC request returns an A2UI DataPart."""

    agent = FakeEnterpriseAgent()
    settings = AppSettings(_env_file=None, google_api_key="test-key")
    app = create_app(settings, agent=agent)  # type: ignore[arg-type]
    extension_uri = agent.agent_card.capabilities.extensions[0].uri
    request = {
        "jsonrpc": "2.0",
        "id": "request-1",
        "method": "message/send",
        "params": {
            "message": {
                "kind": "message",
                "messageId": "message-1",
                "role": "user",
                "parts": [{"kind": "text", "text": "Render a card"}],
                "extensions": [extension_uri],
            }
        },
    }

    response = request_app(app, "POST", "/", json=request)

    assert response.status_code == 200
    payload = response.json()
    assert "error" not in payload
    assert agent.calls[0]["use_a2ui"] is True
    parts = payload["result"]["status"]["message"]["parts"]
    assert parts[0]["kind"] == "data"
    assert parts[0]["metadata"] == {"mimeType": "application/json+a2ui"}


def test_create_app_logs_agent_initialization_failure(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """ASGI construction logs and propagates initialization errors."""

    settings = AppSettings(_env_file=None, google_api_key="test-key")

    def fail_agent(_: AppSettings) -> None:
        """Raise a deterministic initialization failure."""

        raise RuntimeError("agent failed")

    monkeypatch.setattr(server_module, "EnterpriseAgent", fail_agent)

    with pytest.raises(RuntimeError, match="agent failed"):
        create_app(settings)

    assert "Failed to create the A2A ASGI application" in caplog.text


def test_main_configures_logging_and_runs_server(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The CLI configures logging before invoking Uvicorn."""

    settings = AppSettings(
        _env_file=None,
        google_api_key="test-key",
        a2a_host="127.0.0.1",
        a2a_port=9000,
    )
    calls: dict[str, Any] = {}
    monkeypatch.setattr(server_module, "get_settings", lambda: settings)
    monkeypatch.setattr(
        server_module,
        "configure_logging",
        lambda level: calls.update(level=level),
    )
    monkeypatch.setattr(server_module, "create_app", lambda _: "app")
    monkeypatch.setattr(
        server_module.uvicorn,
        "run",
        lambda app, host, port: calls.update(app=app, host=host, port=port),
    )

    server_module.main()

    assert calls == {
        "level": "INFO",
        "app": "app",
        "host": "127.0.0.1",
        "port": 9000,
    }
