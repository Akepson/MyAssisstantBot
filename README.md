# Akepson

**A personal AI assistant that runs on your terms.**

Akepson is an early stage project to build a capable personal assistant around local models and tools you control. The goal is to make the same assistant available from a desktop app, a web interface, and the command line without building three separate brains.

The project started as a small Python and Ollama experiment. We are keeping that spirit: learn by building, make thoughtful decisions, and add complexity only when it earns its place.

> **Project status:** early development. The provider-neutral assistant engine, interactive CLI, versioned model catalogue, ephemeral conversation/SSE API, and a first same-origin browser chat client are available. The React + TypeScript workspace checks the local API, lists installed models, loads and navigates conversations, streams SSE responses, and supports cancellation. The React + TypeScript frontend now includes privacy and memory controls; a Tauri 2 developer-preview shell starts and stops the local Python API automatically. Packaged desktop releases remain in development.

## What we are building

- **Local-first AI:** Ollama is the first model provider, behind an adapter so other providers can be added later.
- **One assistant, several interfaces:** desktop, web, and CLI clients will share the same backend and application logic.
- **Privacy you can understand:** conversations are ephemeral by default. Local history and long-term memory will require an explicit choice.
- **Useful capabilities:** tools, document search, voice, and automation will be introduced behind clear permissions and safety checks.
- **A project you can maintain:** tests, readable documentation, clear dependency management, and a contribution process are part of the product—not cleanup for later.

## Current foundation

The repository currently includes:

- a Python package under `src/myassistant`;
- validated settings loaded from environment variables;
- a provider-neutral streaming conversation use case with model-aware context budgeting and explicit in-memory turn lifecycle;
- an asynchronous Ollama adapter and provider-neutral installed-model catalogue;
- an interactive terminal chat command;
- a FastAPI application with health, model-catalogue, and conversation endpoints, including listing, transcript retrieval, manual renaming, and opt-in SQLite history;
- normalized Server-Sent Events for streamed assistant replies;
- a small responsive browser chat client served by FastAPI, with local model selection, streaming replies, conversation navigation, generated and manually editable titles, and individual deletion;
- a React + TypeScript frontend workspace built with Vite, shared with an initial Tauri 2 desktop development shell;
- an explicitly user-approved long-term memory panel with separate SQLite storage, inspection, editing, export, and deletion;
- unit and API tests;
- Ruff, mypy, pytest, and GitHub Actions checks.

The original `MyBot.py` prototype is intentionally kept while the new engine is built. It will be migrated in small steps rather than discarded in one rewrite.

## Getting started

### Requirements

- Python 3.12 or newer (below 3.16 for now);
- [uv](https://docs.astral.sh/uv/) for dependency and environment management;
- [Ollama](https://ollama.com/) for local model inference.

### Set up the project

```bash
git clone https://github.com/Akepson/MyAssisstantBot.git
cd MyAssisstantBot
uv sync --locked --group dev
cp .env.example .env
```

On Windows PowerShell, use `Copy-Item .env.example .env` instead of `cp`.

### Check Ollama and installed models

Make sure Ollama is installed and running. Check the connection and the configured default model:

```bash
uv run myassistant doctor
uv run myassistant models
```

The default model is `llama3.2`. Install it when it is missing, then start a local chat:

```bash
ollama pull llama3.2
uv run myassistant chat
```

To use another model that is already installed:

```bash
uv run myassistant chat --model qwen2.5
```

Type `/exit` or `/quit` to leave. The current CLI keeps the conversation in memory for the active session only; it does not save messages to disk.

### Run the checks

These commands do not require Ollama:

```bash
uv run myassistant status
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy
```

### Start the React frontend workspace

The new frontend workspace is an early UI scaffold. It checks API health and reads installed local models after bearer-token authentication, but it does not replace the FastAPI-served browser client or implement conversation workflows yet.

    cd frontend
    npm ci
    npm run dev

Start the backend in a second terminal from the repository root with `uv run myassistant serve`. Vite proxies `/health` and `/api` to the loopback API at `127.0.0.1:8000`. Vite serves the development scaffold at `http://127.0.0.1:5173/`. Create the static production bundle with `npm run build`; generated files are written to `frontend/dist/`. Node.js 22.12 or newer and npm 10 or newer are required for frontend work. The development and preview servers bind to loopback only.

### Start the local API

```bash
uv run myassistant serve --reload --port 8000
```

### Run the Tauri desktop preview

See [desktop/README.md](desktop/README.md) for native prerequisites and setup. The first Tauri shell is a developer preview: it starts the Python API from the repository virtual environment on a free loopback port and stops it when the desktop app exits. It does not yet package the Python backend for distribution.

The `serve` command always binds to `127.0.0.1` and does not provide a host override. Do not expose this API on a network; remote access is not supported at this stage. Open `http://127.0.0.1:8000/` for the browser chat client and paste the temporary bearer token shown in the server terminal. The health check at `http://127.0.0.1:8000/health` remains public. The API reference is at `http://127.0.0.1:8000/docs`; versioned API calls require the bearer token.

For command-line requests from another terminal, copy the token printed by the server and export it in that shell (or use the same value configured in `.env`):

```bash
export MYASSISTANT_API_TOKEN='<paste the local API token here>'
```

Create an ephemeral conversation with an installed model:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/conversations \
  -H "Authorization: Bearer $MYASSISTANT_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"model":"llama3:latest"}'
```

The browser also uses `GET /api/v1/conversations` to list sessions and `GET /api/v1/conversations/{id}` to reload one transcript. Titles are generated from the first user message and can be changed through `PATCH /api/v1/conversations/{id}`; the list is ordered by most recent activity. Export one conversation with `GET /api/v1/conversations/{id}/export` or the whole current history with `GET /api/v1/conversations/export`. Both return a versioned JSON download containing only completed user/assistant messages:

```bash
curl -N -X POST http://127.0.0.1:8000/api/v1/conversations/CONVERSATION_ID/messages \
  -H "Authorization: Bearer $MYASSISTANT_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content":"Bonjour !"}'
```

The stream emits `message.started`, optional `message.retrying` and `message.delta` events, then either `message.completed` or `message.failed`. Delete one conversation with `DELETE /api/v1/conversations/{id}`, or clear all current and saved conversations with `DELETE /api/v1/conversations`. The latter is rejected with HTTP 409 while a model turn is active. These endpoints require the same `Authorization` header. In local-history mode, deletions remove the corresponding SQLite records; in ephemeral mode they clear only the current process sessions.

The API binds to loopback in this example. It rejects untrusted Host headers and cross-origin state-changing browser requests. Every `/api/v1` endpoint also requires a bearer token. By default, a temporary token is generated at server startup and printed in the terminal; paste it into the browser's local-connection panel. The token rotates when the server restarts. To keep a stable token, generate one with `openssl rand -hex 32` and set `MYASSISTANT_API_TOKEN` in your ignored `.env` file. The browser keeps the token only in page memory. Keep the loopback bind; this local token is not a reason to expose the API to your network or the Internet.

## Configuration

Settings use the `MYASSISTANT_` environment-variable prefix. Copy `.env.example` to `.env` for local overrides. The `.env` file is ignored by Git and should never contain values you intend to publish.

| Variable | Default | Purpose |
|---|---|---|
| `MYASSISTANT_OLLAMA_HOST` | `http://127.0.0.1:11434` | Local Ollama endpoint |
| `MYASSISTANT_DEFAULT_MODEL` | `llama3.2` | Default installed Ollama model |
| `MYASSISTANT_MAX_CONTEXT_MESSAGES` | `40` | Maximum number of messages sent to the model for one turn |
| `MYASSISTANT_MAX_CONTEXT_TOKENS` | `8192` | Maximum context window requested from Ollama, capped by model metadata |
| `MYASSISTANT_RESERVED_OUTPUT_TOKENS` | `1024` | Tokens reserved for a generated answer |
| `MYASSISTANT_REQUEST_TIMEOUT_SECONDS` | `180` | Maximum duration of one model response, including retries |
| `MYASSISTANT_MAX_RETRIES` | `2` | Bounded retries for transient provider failures before the first output chunk |
| `MYASSISTANT_RETRY_BASE_DELAY_SECONDS` | `0.25` | Base delay for exponential retry backoff |
| `MYASSISTANT_MAX_REQUEST_BODY_BYTES` | `262144` | Maximum HTTP request body size (256 KiB) |
| `MYASSISTANT_MAX_CONCURRENT_GENERATIONS` | `2` | Maximum number of model generations running at once |
| `MYASSISTANT_API_TOKEN` | generated at startup | Optional persistent bearer token; keep it secret in `.env` |
| `MYASSISTANT_PERSISTENCE_MODE` | `ephemeral` | Initial mode until a user choice is saved in the browser; `local` or `ephemeral` |
| `MYASSISTANT_PERSISTENCE_SETTINGS_PATH` | `~/.myassistant/settings.json` | Private JSON file containing the mode selected in Akepson |
| `MYASSISTANT_DATABASE_PATH` | `~/.myassistant/history.sqlite3` | SQLite file used only when persistence mode is `local` |
| `MYASSISTANT_MEMORY_DATABASE_PATH` | `~/.myassistant/memory.sqlite3` | Separate SQLite file for explicitly approved long-term memories |

See [the development guide](docs/DEVELOPMENT.md) for all settings and commands.

## Privacy defaults

The application defaults to ephemeral conversations: no conversation database is created and conversations disappear when the API process stops. In the browser's **Confidentialité** panel, choose **Activer l’historique local** to enable SQLite history immediately. Akepson saves the current conversations and future completed turns to the local database, and restores them after an API restart. The browser choice is stored atomically in `~/.myassistant/settings.json` (override its location with `MYASSISTANT_PERSISTENCE_SETTINGS_PATH`) and takes precedence over `MYASSISTANT_PERSISTENCE_MODE`, which is used only until a browser choice has been saved.

Choose **Désactiver l’historique local** to stop further SQLite reads and writes without deleting existing records. The database file remains on disk; re-enable local history to browse or export those earlier records. The **Supprimer les données locales** control permanently clears current conversations and saved SQLite records, removes the database and its SQLite journal/WAL sidecars, and saves ephemeral mode as the new preference. It is also available when history is already disabled but an older database file remains. The application rejects this operation while a model generation is active. **Tout effacer** remains the lighter option: it removes conversation records but does not remove the SQLite file or disable local history. Deletion is application-level, not a guaranteed forensic overwrite of filesystem backups or external exports. SQLite is not encrypted by Akepson: protect the file with your operating system's disk-encryption feature and keep it out of Git. CLI conversations remain process-local.

Long-term memory is separate from conversation history and is never inferred from chats. In the browser sidebar, add an item, choose a category, and tick the consent checkbox before saving. Akepson retains the consent time and marks each entry as user-confirmed. Approved items can be inspected, edited, exported as JSON, or individually removed; the “Tout supprimer” control removes all memory entries and the separate memory.sqlite3 file. Deleting conversation history does not remove long-term memory. Saved memory is added to future model requests as reference-only context, not appended to chat transcripts. Do not store passwords, API keys, or highly sensitive information. SQLite is not encrypted by Akepson.

Keep `.env`, databases, model data, logs, and personal documents out of Git. The repository includes an `.env.example` with safe development defaults; never put API keys or personal data in it.

## Project documentation

- [Architecture](docs/ARCHITECTURE.md) — how the pieces fit together and the boundaries between them.
- [Assistant engine](docs/ASSISTANT_ENGINE.md) — provider abstraction, streaming events, context selection, and CLI usage.
- [Model management](docs/MODEL_MANAGEMENT.md) — installed-model discovery, local health checks, and model selection.
- [Roadmap](docs/ROADMAP.md) — the planned delivery phases and their acceptance criteria.
- [Delivery plan](docs/DELIVERY_PLAN.md) — realistic milestones for a 10–15 hour weekly schedule.
- [Development guide](docs/DEVELOPMENT.md) — environment setup and everyday commands.
- [Project standards](docs/PROJECT_STANDARDS.md) — language, writing, code, and documentation conventions.
- [Contributing](CONTRIBUTING.md) — how to propose and deliver changes.
- [Security](SECURITY.md) — how to report a security concern responsibly.
- [Architecture decisions](docs/decisions/) — the reasoning behind key technical choices.

## A note on the name

Akepson is the product name used in the application and its documentation for now. The GitHub repository keeps its original name, `MyAssisstantBot`, for continuity, and the Python import package remains `myassistant` so existing commands and code keep working.
