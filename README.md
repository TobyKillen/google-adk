# Python ADK agent with native A2UI and A2A

This Python-only Google Agent Development Kit (ADK) agent returns ordinary
text or native interactive A2UI. It supports two hosts:

1. Local development in the browser bundled with `adk web`.
2. Gemini Enterprise through an Agent-to-Agent (A2A) JSON-RPC endpoint.

The hosts do not currently use the same A2UI version or transport. Keeping
their adapters separate is the most important architectural decision here.

## Start here

Local ADK Web:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
# Add GOOGLE_API_KEY to .env.
python scripts/patch_adk_web_a2ui.py
adk web . --port 8000
```

Local Gemini Enterprise-compatible A2A endpoint:

```bash
source .venv/bin/activate
python -m a2ui_agent.server
curl http://localhost:8080/.well-known/agent-card.json
```

All development checks:

```bash
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
pytest --cov=a2ui_agent
ruff check .
ruff format --check .
python -m compileall -q a2ui_agent scripts tests
python -m pip check
git diff --check
```

## Supported versions

| Dependency or protocol | Version | Why |
|---|---:|---|
| Google ADK | `2.14.0` | Pinned Python ADK and matching local browser build |
| A2UI Agent SDK | `0.11.0` | Parsing, catalogs, schemas, and generation prompts |
| A2UI ADK | `0.3.0` | Connects the A2UI processor to Google ADK |
| A2UI A2A | `0.3.0` | Official A2UI extension and A2A `DataPart` helpers |
| A2A SDK | `0.3.26` | Agent cards, JSON-RPC server, tasks, and protocol models |
| ADK Web A2UI | `v0.8` | Protocol embedded in the ADK 2.14 browser bundle |
| Gemini Enterprise A2UI | `v0.9` | Protocol and catalog supported by Gemini Enterprise |

Dependencies are deliberately pinned in `requirements.txt`. Do not upgrade one
integration package alone: browser structure, schemas, MIME metadata, and A2A
types must be verified together.

## Architecture

```text
                               Shared behavior
                        prompts.py + Pydantic models
                                      |
                    +-----------------+-----------------+
                    |                                   |
            Local ADK Web                         Gemini Enterprise
              A2UI v0.8                              A2UI v0.9
                    |                                   |
       agent.py -> callbacks.py             server.py -> a2a.py
                    |                                   |
        processor.py (basic v0.8)          processor.py (GE catalog v0.9)
                    |                                   |
             transport.py                    official A2A DataParts
                    |                                   |
       patched ADK browser bundle             Gemini Enterprise renderer
```

Shared code owns behavior and validated data. Host-specific code owns protocol
negotiation and serialization. Never pass the local ADK Web envelope into the
A2A service or use an A2A `DataPart` directly in the local callback.

### Local ADK Web flow

1. `adk web` loads `a2ui_agent.agent.root_agent`.
2. `A2uiInstruction` asks the model for A2UI v0.8 when UI is useful.
3. `a2ui_callback` parses the model response.
4. `wrap_for_adk_web` creates the bundled renderer's inline-data envelope.
5. The browser renders the surface.
6. The compatibility bridge forwards actions into the active chat.

### Gemini Enterprise flow

1. Gemini Enterprise discovers `/.well-known/agent-card.json`.
2. The client requests the advertised A2UI v0.9 extension.
3. `A2UIAgentExecutor` validates negotiation and inbound parts.
4. Renderer actions become typed `RendererAction` instances.
5. `EnterpriseAgent` selects its A2UI runner or plain-text runner.
6. The v0.9 processor validates output against the official composite catalog.
7. Official `a2ui.a2a` helpers produce A2A `DataPart` messages.
8. Clients that do not negotiate A2UI receive an ordinary `TextPart`.

## Repository map and ownership

### Application package

| Path | Owns | Why it exists | Change it when |
|---|---|---|---|
| `a2ui_agent/__init__.py` | Package identity and logger | Keeps package imports lightweight | Package metadata changes |
| `a2ui_agent/agent.py` | ADK Web `root_agent` | `adk web` discovers this conventional symbol | Local construction or callback wiring changes |
| `a2ui_agent/a2a.py` | Agent card, enterprise runners, executor, actions | Isolates Gemini Enterprise protocol behavior | A2A capabilities, actions, or execution change |
| `a2ui_agent/server.py` | ASGI composition and Uvicorn entry point | Provides the Cloud Run process boundary | HTTP serving or task storage changes |
| `a2ui_agent/config.py` | Environment-backed settings | Validates configuration before startup | Any environment variable changes |
| `a2ui_agent/models.py` | Internal Pydantic contracts | Stops untyped dictionaries spreading | Domain or wire shapes change |
| `a2ui_agent/prompts.py` | Shared agent behavior | Keeps both hosts behaviorally consistent | Both hosts should change together |
| `a2ui_agent/processor.py` | v0.8 and v0.9 processors | Centralizes catalogs, parsing, validation | Protocols or catalogs change |
| `a2ui_agent/callbacks.py` | ADK after-model conversion | Converts local output into renderer parts | Local callback behavior changes |
| `a2ui_agent/transport.py` | ADK Web-only envelope | Isolates the local browser wire format | The bundled renderer changes |
| `a2ui_agent/adk_web_patch.py` | Compatibility transformation | Restores action round trips in ADK Web 2.14 | ADK Web changes or upstream fixes actions |
| `a2ui_agent/logging_config.py` | Logger and process configuration | Gives modules consistent logging | Log format or handlers change |

### Catalog assets

`a2ui_agent/catalogs/gemini_enterprise_v0_9.json` is an unmodified copy of the
official Gemini Enterprise catalog. Its origin and SHA-256 are in
`a2ui_agent/catalogs/README.md`.

Do not hand-edit the catalog. To update it:

1. Fetch it from the official public repository.
2. Verify its catalog ID and protocol version.
3. Record the new source and checksum.
4. Run processor, A2A, server, and full tests.
5. Verify a real surface in Gemini Enterprise Preview.

### Scripts

`scripts/patch_adk_web_a2ui.py` is deliberately a tiny CLI wrapper. Tested
logic lives in `a2ui_agent/adk_web_patch.py`, where it is importable.

### Test ownership

| Test file | Protects |
|---|---|
| `tests/test_a2a.py` | Agent card, extension, actions, `DataPart`, text fallback |
| `tests/test_server.py` | Discovery and in-process JSON-RPC contract |
| `tests/test_processor.py` | Parsing and enterprise catalog loading |
| `tests/test_callbacks.py` | ADK callback conversion and failures |
| `tests/test_transport.py` | ADK Web encoding, decoding, invalid data |
| `tests/test_models.py` | Pydantic aliases, versions, defaults, validation |
| `tests/test_config.py` | API-key and Vertex AI rules |
| `tests/test_adk_web_patch.py` | Patch safety, guards, and idempotency |
| `tests/test_logging_config.py` | Shared logger behavior |
| `tests/test_quality.py` | Shared logging and docstring conventions |

Tests must not call Gemini or require cloud credentials. HTTP contract tests
use an in-process ASGI transport and deterministic fake agent.

## Configuration

Copy `.env.example` to `.env`. `AppSettings` is the only owner of environment
variables; do not scatter `os.getenv` calls through the application.

| Variable | Default | Required | Purpose |
|---|---|---|---|
| `GOOGLE_API_KEY` | none | When Vertex AI is off | Local Gemini authentication |
| `A2UI_MODEL` | `gemini-3.5-flash-lite` | No | Model used by both runners |
| `GOOGLE_GENAI_USE_VERTEXAI` | `false` | No | Selects Vertex AI credentials |
| `GOOGLE_CLOUD_PROJECT` | none | When Vertex AI is on | Vertex AI project |
| `GOOGLE_CLOUD_LOCATION` | `global` | No | Vertex AI location |
| `A2A_HOST` | `0.0.0.0` | No | Server bind interface |
| `A2A_PORT` | `8080` | No | Server port; Cloud Run `PORT` is accepted |
| `AGENT_URL` | `http://localhost:8080` | For deployment | URL advertised in the agent card |
| `LOG_LEVEL` | `INFO` | No | Minimum application log severity |

Local API-key example:

```dotenv
GOOGLE_API_KEY=your-gemini-api-key
A2UI_MODEL=gemini-3.5-flash-lite
AGENT_URL=http://localhost:8080
LOG_LEVEL=INFO
```

Cloud Run/Vertex AI example:

```dotenv
GOOGLE_GENAI_USE_VERTEXAI=true
GOOGLE_CLOUD_PROJECT=your-project-id
GOOGLE_CLOUD_LOCATION=europe-west1
A2UI_MODEL=gemini-3.5-flash
AGENT_URL=https://your-service.run.app
LOG_LEVEL=INFO
```

Configuration fails fast. Never log secrets or complete user prompts.

## Running locally

### ADK Web

```bash
source .venv/bin/activate
python scripts/patch_adk_web_a2ui.py
adk web . --port 8000
```

Open http://127.0.0.1:8000, select `a2ui_agent`, and ask:

> Render an interactive contact form with name and department fields.

Submit it and confirm the action becomes the next turn and updates the surface.

### A2A endpoint

```bash
source .venv/bin/activate
python -m a2ui_agent.server
```

| Route | Method | Purpose |
|---|---|---|
| `/` | `POST` | A2A JSON-RPC |
| `/.well-known/agent-card.json` | `GET` | Current agent-card discovery |
| `/.well-known/agent.json` | `GET` | Deprecated SDK compatibility route |

The preferred local protocol test is:

```bash
pytest tests/test_server.py tests/test_a2a.py -v
```

## Why the ADK Web patch exists

ADK Web 2.14 renders v0.8 but does not return renderer actions to the active
ADK chat in the required form. The patch adds that action bridge.

Safety properties:

- Targets exactly `google-adk==2.14.0`.
- Verifies known minified fragments before writing.
- Fails closed for unknown or partly patched bundles.
- Is idempotent and cache-busts the changed entry bundle.
- Changes only the active environment's installed ADK assets.

Run it after recreating the environment or reinstalling ADK. Never deploy it
to Gemini Enterprise. Remove it when the pinned ADK Web version supports the
complete action round trip upstream; retain the contract tests.

## Deploying to Cloud Run

```bash
gcloud services enable \
  aiplatform.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  run.googleapis.com \
  discoveryengine.googleapis.com

gcloud run deploy a2ui-adk-agent \
  --source . \
  --region YOUR_REGION \
  --command python \
  --args=-m,a2ui_agent.server \
  --set-env-vars GOOGLE_GENAI_USE_VERTEXAI=true,GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID,GOOGLE_CLOUD_LOCATION=YOUR_REGION,A2UI_MODEL=gemini-3.5-flash
```

Set the public URL after the first deployment:

```bash
SERVICE_URL=$(gcloud run services describe a2ui-adk-agent \
  --region YOUR_REGION \
  --format='value(status.url)')

gcloud run services update a2ui-adk-agent \
  --region YOUR_REGION \
  --update-env-vars AGENT_URL="$SERVICE_URL"

curl "$SERVICE_URL/.well-known/agent-card.json"
```

The runtime service account needs Vertex AI permission. The Gemini Enterprise
service agent needs `roles/run.invoker`. Register the URL as an A2A agent, then
use Gemini Enterprise Agents Preview for the final renderer test.

## Gemini Enterprise acceptance test

Prompt:

> Show an interactive form containing name and department fields and a submit
> button.

The integration passes when:

1. The form renders natively, not as JSON or Markdown.
2. Both inputs accept values.
3. Submit produces a structured v0.9 action.
4. The agent reads the action context.
5. The surface updates or is followed by confirmation UI.
6. A client without the extension still receives readable text.
7. Logs contain lifecycle context without secrets or full prompts.

## Logging and error handling

Every production module gets its logger through `get_logger(__name__)` from
`logging_config.py`. Entry points call `configure_logging` once.
`tests/test_quality.py` enforces the convention.

Expected failures are handled at their boundary:

- Pydantic rejects invalid settings and protocol data.
- Catalog failures are logged and re-raised.
- Invalid model A2UI falls back to safe text where possible.
- Invalid renderer actions are ignored and logged.
- ADK/A2A failures are logged with task or context identifiers and re-raised.
- Startup and patch failures produce actionable logs and nonzero exits.

Do not wrap pure transformations in broad exception blocks. Catch errors where
the code can add context, recover, or translate them into a protocol response.
Never silently swallow an exception.

## Data-model conventions

- Use Pydantic for configuration, domain objects, and wire envelopes.
- Use external camelCase aliases and internal snake_case names.
- Preserve exact protocol literals such as `v0.9`.
- Use `Field(default_factory=...)` for mutable defaults.
- Validate untrusted dictionaries before reading them.
- Keep SDK models authoritative for catalog/schema validation.
- Do not duplicate SDK-owned schemas by hand.

## Rules for coding agents

Before editing:

1. Read this README and target module docstrings.
2. Decide whether the change is shared, ADK Web v0.8, or A2A v0.9.
3. Check `git status` and preserve unrelated work.
4. Consult public A2UI sources for protocol/catalog changes.

While editing:

1. Keep the project Python-only.
2. Put environment variables in `AppSettings` and `.env.example`.
3. Use Pydantic at untrusted boundaries.
4. Use `get_logger(__name__)` and add contextual error handling.
5. Never log secrets or full prompts.
6. Add docstrings to every module, class, method, and function.
7. Update the focused tests for the changed ownership area.

Before handoff:

```bash
pytest --cov=a2ui_agent
ruff check .
ruff format --check .
python -m compileall -q a2ui_agent scripts tests
python -m pip check
git diff --check
```

Coverage is branch-aware and must stay at or above 80%. Test success and error
paths. Never weaken quality rules merely to make a change pass.

## Common change recipes

### Add an environment variable

Add a typed `AppSettings` field, update `.env.example`, test valid and invalid
values, and update the configuration table above.

### Change agent behavior

Edit `prompts.py` when both hosts should change. Put host-only behavior in its
adapter. Preserve plain text when UI is unnecessary or not negotiated.

### Add an A2UI action

Update `RendererAction` only if the wire shape changes. Update the action
translation/dispatcher, test missing and invalid context, then exercise it in
Gemini Enterprise Preview.

### Upgrade ADK

Update the pin, inspect the installed renderer and A2UI version, determine
whether the patch remains necessary, and never adapt minified targets
speculatively. Run local render/action tests and the full suite.

### Upgrade A2UI

Compare Agent SDK, ADK, A2A, and protocol releases. Confirm Gemini Enterprise
support, update processors/catalogs deliberately, verify MIME types and
extension URIs, and test both hosts independently.

## Troubleshooting

### Agent fails during import

Check `GOOGLE_API_KEY`, or enable Vertex AI and provide
`GOOGLE_CLOUD_PROJECT`.

### UI renders but ADK Web buttons do nothing

Re-run the patch script, hard-refresh, and confirm ADK is exactly the pinned
version.

### Gemini Enterprise shows raw JSON or text

Check the card, requested extension, catalog ID, MIME metadata, and Cloud Run
logs. The client must request
`https://a2ui.org/a2a-extension/a2ui/v0.9`.

### Agent card advertises localhost in Cloud Run

Set `AGENT_URL` to the deployed HTTPS URL and update the service.

### Catalog fails to load

Confirm the catalog exists and its hash matches `catalogs/README.md`. Do not
replace it with the v0.8 basic catalog.

### Coverage falls after defensive code

Test the new exception and fallback branches. Error behavior is part of the
product contract.

## Generated and local state

Git ignores secrets, virtual environments, bytecode, tool caches, coverage,
`a2ui_agent/.adk/` sessions, and JavaScript dependency trees. Do not commit API
keys, session databases, virtual environments, or patched `site-packages`.

## Upstream references

- A2UI: https://github.com/a2ui-project/a2ui
- A2UI A2A Python package:
  https://github.com/a2ui-project/a2ui/tree/main/python/a2ui_a2a
- Gemini Enterprise v0.9 sample:
  https://github.com/a2ui-project/a2ui/tree/main/samples/community/agent/adk/gemini_enterprise/v0_9
- Google Cloud deployment guide:
  https://docs.cloud.google.com/gemini/enterprise/docs/a2ui-agents/tutorial-host-agent-cloud-run

When documentation and installed behavior disagree, preserve tests, verify the
current public implementation, and document the compatibility decision here.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), the [Code of Conduct](CODE_OF_CONDUCT.md)
and the [security policy](SECURITY.md).

## Licence

Released under the [MIT License](LICENSE). The Gemini Enterprise catalog in
`a2ui_agent/catalogs/` is copied from the
[A2UI project](https://github.com/a2ui-project/a2ui) and keeps its own licence.
