# MyAssisstantBot

**A personal AI assistant that runs on your terms.**

MyAssisstantBot is an early-stage project to build a capable personal assistant around local models and tools you control. The goal is to make the same assistant available from a desktop app, a web interface, and the command line—without building three separate brains.

The project started as a small Python and Ollama experiment. We are keeping that spirit: learn by building, make thoughtful decisions, and add complexity only when it earns its place.

> **Project status:** early development. The current branch lays the foundations; the full desktop and web experiences are not available yet.

## What we are building

- **Local-first AI:** Ollama is the first model provider, with an adapter boundary so other providers can be added later.
- **One assistant, several interfaces:** desktop, web, and CLI clients share the same backend and application logic.
- **Privacy you can understand:** conversations are ephemeral by default. Local history and long-term memory will require an explicit choice.
- **Useful capabilities:** tools, document search, voice, and automation will be introduced behind clear permissions and safety checks.
- **A project you can maintain:** tests, readable documentation, clear dependency management, and a contribution process are part of the product—not cleanup for later.

## Current foundation

The repository currently includes:

- a Python package under `src/myassistant`;
- validated settings loaded from environment variables;
- a minimal FastAPI application and health endpoint;
- a small CLI status command;
- unit and API tests;
- Ruff, mypy, pytest, and GitHub Actions checks.

The original `MyBot.py` prototype is intentionally kept while the new engine is built. It will be migrated in small steps rather than discarded in one rewrite.

## Getting started

### Requirements

- Python 3.12 or newer (below 3.16 for now);
- [uv](https://docs.astral.sh/uv/) for dependency and environment management;
- [Ollama](https://ollama.com/) when you start using the local model provider.

### Set up the project

```bash
git clone https://github.com/Akepson/MyAssisstantBot.git
cd MyAssisstantBot
uv sync --group dev
cp .env.example .env
```

On Windows PowerShell, use `Copy-Item .env.example .env` instead of `cp`.

The current foundation commands do not need Ollama to be running:

```bash
uv run myassistant status
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy
```

To start the local API during development:

```bash
uv run uvicorn myassistant.api.app:app --reload --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000/docs` for the local API reference or visit `http://127.0.0.1:8000/health` for its health check.

The API binds to loopback in this example. Do not expose it to your network or the Internet until remote access has authentication, TLS, and an explicit security review.

## Privacy defaults

The application defaults to `MYASSISTANT_PERSISTENCE_MODE=ephemeral`, which is currently the only supported mode. This foundation does not write conversation history to disk. Local history and long-term memory will be introduced later as explicit opt-in features.

Keep `.env`, databases, model data, logs, and personal documents out of Git. The repository includes an `.env.example` with safe development defaults; never put API keys or personal data in it.

## Project documentation

- [Architecture](docs/ARCHITECTURE.md) — how the pieces fit together and the boundaries between them.
- [Assistant engine](docs/ASSISTANT_ENGINE.md) — provider abstraction, streaming events, context selection, and CLI usage.
- [Roadmap](docs/ROADMAP.md) — the planned delivery phases and their acceptance criteria.\n- [Delivery plan](docs/DELIVERY_PLAN.md) — realistic milestones for a 10–15 hour weekly schedule.
- [Development guide](docs/DEVELOPMENT.md) — environment setup and everyday commands.
- [Project standards](docs/PROJECT_STANDARDS.md) — language, writing, code, and documentation conventions.
- [Contributing](CONTRIBUTING.md) — how to propose and deliver changes.
- [Security](SECURITY.md) — how to report a security concern responsibly.
- [Architecture decisions](docs/decisions/) — the reasoning behind key technical choices.

## A note on the name

The repository keeps its original name, `MyAssisstantBot`, for continuity. The Python import package is named `myassistant` so it is straightforward to use in code.
