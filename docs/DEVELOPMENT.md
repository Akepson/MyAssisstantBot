# Development guide

This guide covers the Python foundation, local interactive chat, API, and the first same-origin browser client. The browser client is a deliberately small HTML/CSS/JavaScript layer over the existing API; it does not duplicate assistant logic.

## Requirements

- Python 3.12–3.15;
- [uv](https://docs.astral.sh/uv/);
- Git;
- [Ollama](https://ollama.com/) for interactive chat and model discovery;
- Node.js 22.12 or newer and npm 10 or newer (for the React frontend); Rust stable/Cargo and the Tauri system prerequisites (for the desktop preview).

Ollama does not need to be running for the health endpoint, CLI status command, or automated tests. The model-list API endpoint does require Ollama.

## First-time setup

```bash
git clone https://github.com/Akepson/MyAssisstantBot.git
cd MyAssisstantBot
uv sync --locked --group dev
cp .env.example .env
```

On Windows PowerShell, replace the last command with:

```powershell
Copy-Item .env.example .env
```

## Check Ollama and installed models

Make sure Ollama is running, then inspect the local model catalogue and the configured default:

```bash
uv run myassistant doctor
uv run myassistant models
```

If the default model is missing, pull it with the Ollama CLI (the default is `llama3.2`):

```bash
ollama pull llama3.2
```

## Start a local chat

```bash
ollama pull llama3.2
uv run myassistant chat
```

Choose another model that is already installed with:

```bash
uv run myassistant chat --model qwen2.5
```

Use `/exit` or `/quit` to leave the chat. The current CLI stores conversation context in memory for the active session only.

## Useful commands

```bash
# Show the active local configuration
uv run myassistant status

# Check Ollama connectivity and the configured default model
uv run myassistant doctor

# List locally installed models
uv run myassistant models

# Run the API on this computer only
uv run myassistant serve --reload --port 8000

# Run the test suite
uv run pytest

# Run tests and report coverage
uv run pytest --cov

# Check lint and formatting
uv run ruff check src tests
uv run ruff format --check src tests

# Check backend types
uv run mypy

# Run the React frontend checks (from frontend/)
npm ci
npm run build
npm test
```

## React frontend workspace

The `frontend/` directory contains the initial React + TypeScript workspace used to build the shared web and desktop interface. It is intentionally separate from the Python package and does not replace the FastAPI-served browser client yet.

    cd frontend
    npm ci
    npm run dev

The Vite development server listens on `127.0.0.1:5173`. Start the Python API in a second terminal from the repository root with `uv run myassistant serve`; Vite proxies `/health` and `/api` to `http://127.0.0.1:8000`. The React shell checks API health, lists installed local models, and loads conversations, privacy settings, and user-approved memories after the user enters the bearer token shown in the server terminal. It creates conversations on first send, opens transcripts, supports rename and JSON export, renders named SSE retry/delta/terminal events, and supports cancellation. The privacy view controls ephemeral or SQLite-backed history, full-history deletion, and separately managed long-term memories with explicit consent and export. If a stream ends without a terminal event, the original message returns to the composer for deliberate resubmission; the client never automatically replays the POST. Run `npm run build` for the production type check and static bundle, and `npm test` for the SSE protocol parser tests. The build output is written to `frontend/dist/`. Vite uses relative asset paths so the static bundle can later be hosted by a Tauri desktop shell without assuming a root URL. The preview server also binds to loopback. Node.js 22.12+ and npm 10+ are required.

## Configuration

Settings use the `MYASSISTANT_` environment-variable prefix. Copy `.env.example` to `.env` for local overrides. The `.env` file is ignored by Git and should never contain values you intend to publish.

| Variable | Default | Purpose |
|---|---|---|
| `MYASSISTANT_ENVIRONMENT` | `development` | Controls development-only API documentation |
| `MYASSISTANT_LOG_LEVEL` | `INFO` | Application log level |
| `MYASSISTANT_OLLAMA_HOST` | `http://127.0.0.1:11434` | Local Ollama endpoint |
| `MYASSISTANT_DEFAULT_MODEL` | `llama3.2` | Default installed Ollama model |
| `MYASSISTANT_MAX_CONTEXT_MESSAGES` | `40` | Maximum number of messages sent to the model for one turn |
| `MYASSISTANT_MAX_CONTEXT_TOKENS` | `8192` | Maximum context window Akepson requests from Ollama, capped further by model metadata |
| `MYASSISTANT_RESERVED_OUTPUT_TOKENS` | `1024` | Maximum tokens reserved for the model's response (also limited to one quarter of the context window) |
| `MYASSISTANT_REQUEST_TIMEOUT_SECONDS` | `180` | Maximum duration of one model response, including retries and backoff |
| `MYASSISTANT_MAX_RETRIES` | `2` | Retry attempts after the initial provider connection, only for transient failures before the first output chunk |
| `MYASSISTANT_RETRY_BASE_DELAY_SECONDS` | `0.25` | Base delay for exponential retry backoff |
| `MYASSISTANT_MAX_REQUEST_BODY_BYTES` | `262144` | Maximum HTTP request body size (256 KiB) |
| `MYASSISTANT_MAX_CONCURRENT_GENERATIONS` | `2` | Maximum number of model generations running at once |
| `MYASSISTANT_API_TOKEN` | generated at startup | Optional persistent bearer token; keep it secret in `.env` |
| `MYASSISTANT_PERSISTENCE_MODE` | `ephemeral` | `ephemeral` or explicit opt-in `local` history |
| `MYASSISTANT_DATABASE_PATH` | `~/.myassistant/history.sqlite3` | SQLite file used only in local mode |

Context selection keeps the first system instruction and latest user message, then trims the oldest history against both the message-count and estimated-token budgets. Ollama model metadata supplies the context window where available; Akepson caps it at 8192 tokens by default and reserves output room. The estimator uses UTF-8 size and message framing rather than a model tokenizer, so it is approximate. When metadata is unavailable, a conservative 4096-token window is used. Transient provider failures are retried up to two times by default, with exponential backoff. Retries are allowed only before the first output chunk; once text has been streamed, Akepson does not restart the model request. The API emits a `message.retrying` SSE event. If the browser stream ends without a completed or failed event, the original text is restored to the composer for manual resubmission; the client never blindly replays a POST. The request timeout bounds the full streaming turn; timed-out requests return a readable error and are not added to the active chat history.

The default `ephemeral` mode does not create a database or write conversation content to disk. To opt in to local history, set `MYASSISTANT_PERSISTENCE_MODE=local` in your ignored `.env` file, or use the authenticated React privacy controls to switch modes without restarting the API. Completed conversations are stored in SQLite at `~/.myassistant/history.sqlite3` by default; override it with `MYASSISTANT_DATABASE_PATH` when needed. Switching back to ephemeral mode stops loading and writing history but retains the existing file. The React privacy view can export conversations as versioned JSON and permanently remove the local history database after confirmation. This is application-level deletion, not a forensic secure erase. SQLite is not encrypted by this application; use OS-level disk encryption and keep database files out of Git.

Long-term memory is stored separately from conversation history. It is never inferred or created automatically. The React privacy view lets users inspect, add, edit, export, and delete entries. Every write requires a fresh explicit confirmation; approved memories expose their consent timestamp and provenance. The independent memory database can be purged without deleting chat history. Do not store passwords, API keys, or highly sensitive personal information.

The committed `uv.lock` records the exact dependency resolution for the supported Python range. Install with `uv sync --locked --group dev`; this fails rather than silently changing the lockfile. When dependencies change, update `pyproject.toml`, run `uv lock`, review the lockfile diff, and commit both files.

## Local API

Start the API with the command above, then check:

- `http://127.0.0.1:8000/health` for a small health response;
- `http://127.0.0.1:8000/docs` for the development API reference;
- `http://127.0.0.1:8000/api/v1/models` to list installed Ollama models as JSON.

The model catalogue endpoint is read-only. It returns a provider-neutral model name and optional size, parameter-count, and quantization metadata. The conversation endpoints keep a session registry in process memory, verify that the selected model is installed, and stream start/delta/completion/failure events as Server-Sent Events (SSE). Completed turns are committed to that in-memory session; failed or cancelled turns are not added to model context. Authenticated `GET /api/v1/conversations` lists sessions by recent activity, `GET /api/v1/conversations/{id}` returns one completed transcript, and `PATCH /api/v1/conversations/{id}` renames a session. Titles are generated from the first user message unless manually changed; manual titles are trimmed and limited to 80 characters. Sessions disappear when the API process stops.

### Use the browser client

Start the API with Uvicorn, then open http://127.0.0.1:8000/ in your browser. The page loads the installed model catalogue and the current process's temporary conversation list after authentication. It creates a new ephemeral conversation on the first message, generates its title from that first message, and displays SSE deltas as they arrive. Select an item in the sidebar to reopen its transcript, use the pencil control to rename it, use **Nouvelle discussion** to start another without deleting earlier sessions, or delete an individual session from the sidebar. Choose a different model by starting a new discussion. The Stop button aborts the active fetch request; this is the first browser path for exercising stream cancellation, but it does not replace a dedicated transport-disconnect integration test.

The client is served by the same FastAPI origin under the root and /assets paths. The current view and access token live only in page memory: the client does not use localStorage, sessionStorage, cookies, or a separate frontend service. Conversation metadata and completed messages stay only in the API process memory. Refreshing or reopening the page requires entering the token again, after which the sidebar reloads the still-active temporary sessions. Starting a new discussion leaves existing sessions intact; deleting one from the sidebar removes that session from server memory. All sessions disappear when the API process stops.

In the terminal where you run `curl`, export the token shown by the server (or use the same value configured in `.env`):

```bash
export MYASSISTANT_API_TOKEN='<paste the local API token here>'
```

Create a conversation:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/conversations \
  -H "Authorization: Bearer $MYASSISTANT_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"model":"llama3:latest"}'
```

Send a message and keep the stream unbuffered (replace `CONVERSATION_ID` with the returned ID):

```bash
curl -N -X POST http://127.0.0.1:8000/api/v1/conversations/CONVERSATION_ID/messages \
  -H "Authorization: Bearer $MYASSISTANT_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content":"Bonjour !"}'
```

Delete the session when you are finished:

```bash
curl -X DELETE http://127.0.0.1:8000/api/v1/conversations/CONVERSATION_ID \
  -H "Authorization: Bearer $MYASSISTANT_API_TOKEN"
```

Tests inject fake providers and do not download models or require Ollama. Stream cancellation is covered at the application-service and ASGI-disconnect levels. The ASGI test confirms that a disconnected response closes the provider iterator, marks the active turn as cancelled, and does not commit partial output. The browser Stop button has also been manually verified against the local Ollama model.

The supported `myassistant serve` command always binds Uvicorn to `127.0.0.1` and has no host override. The app accepts Host values for 127.0.0.1 and localhost, rejects other Host values, and rejects cross-origin POST, PUT, PATCH, and DELETE requests. Every `/api/v1` endpoint requires a bearer token, including requests from `curl` without an Origin header. `/health`, the root page, and static browser assets remain public so the client can show its login screen. Request bodies are capped at 256 KiB by default, including streamed bodies without a Content-Length header. At most two Ollama generations run at once by default; additional turns wait for a generation slot. Both limits are configurable through the settings above.

When `MYASSISTANT_API_TOKEN` is not set, the API generates a temporary token on each startup and prints it once in the server terminal. Paste it into the browser's **Connexion locale** field. The browser keeps the token only in the active page memory; refreshing the page requires entering it again. The token changes when the server restarts. For a stable local token, generate one with `openssl rand -hex 32` and add `MYASSISTANT_API_TOKEN=<token>` to `.env`. Never commit `.env` or paste the token into source code. For `curl`, export `MYASSISTANT_API_TOKEN` in the same shell and send `Authorization: Bearer $MYASSISTANT_API_TOKEN` with every `/api/v1` request. Keep the loopback bind and do not expose the API or browser client to a network at this stage.

## Before opening a pull request

Run the full set of checks:

```bash
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy
uv run pytest
```

If you change behavior or configuration, update the README or the relevant guide in the same change.

## Tauri desktop developer preview

The native shell lives in `desktop/src-tauri/` and reuses the React app from `frontend/`. Install the operating-system prerequisites from the [Tauri v2 guide](https://v2.tauri.app/start/prerequisites/), prepare the Python environment with `uv sync --locked --group dev`, install the frontend dependencies, and install the matching Tauri CLI:

```bash
cd frontend
npm ci
cd ../desktop
cargo install tauri-cli --version 2.13.1
cargo tauri dev
```

The desktop runtime launches the Python API from the repository `.venv` using Rust's process API, selects an available loopback port, creates a fresh per-run bearer token, waits for an authenticated readiness check, and terminates the owned backend on application exit. The Tauri-specific CORS allowance is enabled only in the child process launched by this desktop shell. Browser-run APIs retain their normal same-origin restrictions. The token is passed to the React app through native IPC and remains memory-only.

The `cargo tauri dev` path remains the developer preview. On macOS, `cargo tauri build --bundles dmg` now invokes the PyInstaller sidecar build, stages the native backend executable, and asks Tauri to package it beside the desktop executable. The packaged runtime uses `~/.myassistant/` as its working directory and reads an optional `~/.myassistant/.env`; it never overwrites the repository `.env`. The first macOS package is an unsigned local-validation build. Apple signing/notarization, update support, and Intel/Apple Silicon release artifacts still need separate validation. See [desktop/README.md](../desktop/README.md) for details.
