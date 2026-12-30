# Contributing

Bug reports, ideas, documentation fixes and code are all welcome. Search the
existing issues first, and open one before starting a large change.

## Set up

```sh
git clone https://github.com/TobyKillen/google-adk.git
cd google-adk
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

The tests need no API key. To run the agent itself, follow the
[README](README.md#start-here).

## Check your change

```sh
pytest --cov=a2ui_agent
ruff check .
ruff format --check .
```

## Pull requests

1. Branch from `master`.
2. Keep each change small, and explain what it does and how you tested it.
3. Update the README when behaviour changes.
4. Follow the design rules in the README, and keep the ADK Web and A2A adapters separate.
5. Never commit `.env`, API keys or tokens.

By contributing, you agree that your work is released under the
[MIT Licence](LICENSE) and that you will follow the
[Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately, as
described in the [security policy](SECURITY.md).
