# Development guide

This guide covers the current Python foundation, local interactive chat, and first read-only API endpoint. Desktop and web development instructions will be added when those applications are introduced.

## Requirements

- Python 3.12–3.15;
- [uv](https://docs.astral.sh/uv/);
- Git;
- [Ollama](https://ollama.com/) for interactive chat and model discovery.

Ollama does not need to be running for the health endpoint, CLI status command, or automated tests. The model-list API endpoint does require Ollama.

## First-time setup

```bash
git clone https://github.com/Akepson/MyAssisstantBot.git
cd MyAssisstantBot
uv sync --group dev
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
uv run uvicorn myassistant.api.app:app --reload --host 127.0.0.1 --port 8000

# Run the test suite
uv run pytest

# Run tests and report coverage
uv run pytest --cov

# Check lint and formatting
uv run ruff check src tests
uv run ruff format --check src tests

# Check backend types
uv run mypy
```

## Configuration

Settings use the `MYASSISTANT_` environment-variable prefix. Copy `.env.example` to `.env` for local overrides. The `.env` file is ignored by Git and should never contain values you intend to publish.

| Variable | Default | Purpose |
|---|---|---|
| `MYASSISTANT_ENVIRONMENT` | `development` | Controls development-only API documentation |
| `MYASSISTANT_LOG_LEVEL` | `INFO` | Application log level |
| `MYASSISTANT_OLLAMA_HOST` | `http://127.0.0.1:11434` | Local Ollama endpoint |
| `MYASSISTANT_DEFAULT_MODEL` | `llama3.2` | Default installed Ollama model |
| `MYASSISTANT_MAX_CONTEXT_MESSAGES` | `40` | Maximum number of messages sent to the model for one turn |
| `MYASSISTANT_REQUEST_TIMEOUT_SECONDS` | `180` | Maximum duration of one model response |
| `MYASSISTANT_PERSISTENCE_MODE` | `ephemeral` | Current privacy mode; only ephemeral behavior is implemented |

The context setting is a message-count limit, not a token counter. The engine keeps the first system instruction and the most recent messages within this bound. A provider-aware token budget will be considered separately. The request timeout bounds the full streaming turn; timed-out requests return a readable error and are not added to the active chat history.

The persistence setting makes the current privacy default explicit. `ephemeral` is the only supported value today; local history will be introduced later as an opt-in feature. No conversation storage is implemented in this foundation.

`uv sync` creates or updates `uv.lock` when dependencies are resolved. Commit that file whenever dependencies change so every developer and CI run uses the same resolved versions.

## Local API

Start the API with the command above, then check:

- `http://127.0.0.1:8000/health` for a small health response;
- `http://127.0.0.1:8000/docs` for the development API reference;
- `http://127.0.0.1:8000/api/v1/models` to list installed Ollama models as JSON.

The model catalogue endpoint is read-only. It returns a provider-neutral model name and optional size, parameter-count, and quantization metadata. The conversation endpoints keep a session registry in process memory, verify that the selected model is installed, and stream start/delta/completion/failure events as Server-Sent Events (SSE). Completed turns are committed to that in-memory session; failed or cancelled turns are not added to model context. Sessions disappear when the API process stops.

Create a conversation:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/conversations \
  -H "Content-Type: application/json" \
  -d '{"model":"llama3:latest"}'
```

Send a message and keep the stream unbuffered (replace `CONVERSATION_ID` with the returned ID):

```bash
curl -N -X POST http://127.0.0.1:8000/api/v1/conversations/CONVERSATION_ID/messages \
  -H "Content-Type: application/json" \
  -d '{"content":"Bonjour !"}'
```

Delete the session when you are finished:

```bash
curl -X DELETE http://127.0.0.1:8000/api/v1/conversations/CONVERSATION_ID
```

Tests inject fake providers and do not download models or require Ollama. Stream cancellation is covered at the application-service level; a full browser/desktop disconnect test remains part of end-to-end API hardening.

The API example binds to loopback. Keep that setting unless you have deliberately configured and reviewed authentication, TLS, and network access controls. Do not expose the API to a network at this stage.

## Before opening a pull request

Run the full set of checks:

```bash
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy
uv run pytest
```

If you change behavior or configuration, update the README or the relevant guide in the same change.
