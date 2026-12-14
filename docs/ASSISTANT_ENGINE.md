# Assistant engine

The assistant engine is the part of Akepson that understands a conversation request and coordinates a model response. It is deliberately independent of the terminal, desktop, web, and HTTP frameworks.

This document describes the provider-neutral engine, the terminal client, and the first local API conversation flow. Durable conversation persistence and desktop/web clients are separate roadmap items.

## The request path

```text
CLI input
   |
   v
ChatMessage (domain type)
   |
   v
StreamAssistantReply (application use case)
   |
   +--> select_context()
   |
   v
LLMProvider (application-owned protocol)
   |
   v
OllamaProvider (infrastructure adapter)
   |
   v
Ollama AsyncClient
   |
   v
ProviderChunk --> normalized assistant stream events --> CLI output
```

The API's `ConversationSessionService` calls the same `StreamAssistantReply` use case as the terminal client. Desktop and web clients will consume the API rather than connecting to Ollama themselves.

## Domain messages

`ChatMessage` is a small immutable domain value containing a role and non-empty content. `MessageRole` currently supports `system`, `user`, and `assistant`.

The domain does not import Ollama SDK types, FastAPI models, or persistence models. This keeps conversation rules testable without those technologies.

## Conversation and turn lifecycle

`Conversation` is the in-memory aggregate for one chat session. It owns committed messages and allows at most one active `Turn`.

A turn moves through four states: `streaming`, `completed`, `failed`, or `cancelled`. The user message for an active turn is included in the provider context but is not committed to conversation history yet. The user and assistant messages are added together only after a `StreamCompleted` event.

Failed and cancelled turns remain available as in-memory turn metadata, while their unfinished user message is excluded from subsequent model context. The CLI uses this aggregate directly. The aggregate does not persist data; durable history remains a separate opt-in feature.

## The provider port

`LLMProvider` is an application-owned protocol. A provider implements an asynchronous `stream_chat` method and yields `ProviderChunk` values.

The application sees only message roles, text, and normalized chunks. It does not need to know how a particular provider authenticates, formats a request, or represents a response.

The first implementation is `OllamaProvider`. It uses Ollama's asynchronous Python client with streaming enabled, then converts each response fragment into a `ProviderChunk`. Provider-specific errors are converted into `LLMProviderError` with a safe code and user-facing message.

The implementation follows the official [Ollama Python library streaming examples](https://github.com/ollama/ollama-python#async-client).

## Stream events

`StreamAssistantReply.execute()` emits a stable event sequence:

| Event | Meaning |
|---|---|
| `StreamStarted` | The request has passed validation and is starting |
| `StreamRetrying` | A transient pre-output provider failure is being retried with bounded backoff |
| `StreamDelta` | A new piece of assistant text is available |
| `StreamCompleted` | The full assistant response is ready to be added to session history |
| `StreamFailed` | A safe error code and message are available |

A successful request always ends with `StreamCompleted`, even when the provider emits only one text fragment. A failed request ends with `StreamFailed`. Cancellation is intentionally re-raised so the caller can stop the work rather than treating a cancelled response as a normal provider failure.

A client must not add an assistant message to conversation history until it receives `StreamCompleted`. Both the CLI and API session service follow this rule through the Conversation aggregate, which commits the user and assistant messages together only after a completed event. The API serializes these events as `message.started`, `message.retrying`, `message.delta`, `message.completed`, and `message.failed` SSE events.

## Context window

Context selection applies two independent limits:

- `MYASSISTANT_MAX_CONTEXT_MESSAGES` defaults to `40` and remains a hard message-count ceiling;
- `MYASSISTANT_MAX_CONTEXT_TOKENS` defaults to `8192` and caps the context window Akepson requests from Ollama;
- `MYASSISTANT_RESERVED_OUTPUT_TOKENS` defaults to `1024` and reserves room for the generated answer (the effective reserve is also limited to one quarter of the selected context window);
- the first system instruction and latest user message are retained; older messages are removed from the oldest end until the estimated prompt fits.

Ollama model information is queried for the configured `num_ctx` value or the model architecture's `context_length`. Akepson caps that value at its configured token-window limit and sends the selected `num_ctx` and `num_predict` values with each request. When metadata is unavailable, the engine uses a conservative 4096-token fallback window. Context estimation is tokenizer-independent: it estimates from UTF-8 content size and message framing, so it is a useful budget rather than an exact token count. The current model-provider contract does not expose a tokenizer for arbitrary submitted prompts.

If the required system instruction and latest user message alone exceed the available prompt budget, the request ends with a safe `context_budget_exceeded` event instead of silently dropping either message. Model requests are also bounded by `MYASSISTANT_REQUEST_TIMEOUT_SECONDS`, which defaults to `180` seconds. A timeout produces a safe `StreamFailed` event. Explicit user cancellation still propagates to the caller.

## Retry and reconnect behavior

The engine retries transient provider failures only when they occur before the first non-empty output delta:

- `MYASSISTANT_MAX_RETRIES` defaults to `2`, meaning at most three provider attempts;
- `MYASSISTANT_RETRY_BASE_DELAY_SECONDS` defaults to `0.25`; delays grow exponentially between attempts;
- the retries and backoff share the existing `MYASSISTANT_REQUEST_TIMEOUT_SECONDS` overall deadline;
- Ollama network/connection failures and HTTP 408, 425, 429, and 5xx responses are marked retryable; missing models and other client errors are not;
- once a `message.delta` has been emitted, the engine never restarts the provider stream, avoiding duplicated or contradictory text;
- cancellation is never retried and stops any pending backoff immediately.

The API exposes each reconnect attempt as `message.retrying` with the next attempt number, maximum attempts, and delay. The browser shows this state while the server retries its connection to the local model provider. A browser transport interruption is different: because replaying a POST could duplicate a request that the server already accepted, the client does not automatically resubmit it. When an SSE stream closes without `message.completed` or `message.failed`, the browser marks the response incomplete and restores the original user text in the composer for deliberate resubmission. Explicit Stop remains a cancellation and does not restore the message automatically.

This is bounded provider reconnection, not resumable SSE: output already sent to a browser cannot be replayed or resumed from a token offset. A future durable request/job API could add resumable event history if that becomes necessary.

## Privacy behavior

The CLI keeps the current conversation in memory for the lifetime of the process. API sessions are held in an in-process registry and can be deleted explicitly. Neither client writes messages or model responses to disk. Durable history and long-term memory are separate opt-in features and are not implemented by this engine slice.

The assistant engine does not log prompts, completions, or imported content. Provider errors returned to the user are deliberately less detailed than the underlying SDK exceptions.

## Run it

After installing the project and starting Ollama, pull the configured model and start a chat:

```bash
ollama pull llama3.2
uv run myassistant chat
```

You can choose another locally installed model:

```bash
uv run myassistant chat --model qwen2.5
```

Use `/exit` or `/quit` to end the session.

## Test it without a model

The engine and provider adapter have unit tests using fake providers and a fake Ollama client. The normal test suite does not require an Ollama daemon or a model download:

```bash
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy
```

A live local-model smoke test is still useful before a release, but it is not part of the fast CI test suite.

## Model management

Model discovery is a separate capability from chat streaming. The `ModelCatalogProvider` protocol returns immutable, provider-neutral `AvailableModel` records. The Ollama adapter implements it using the local model-list operation.

Use these commands to inspect the local runtime:

```bash
uv run myassistant doctor
uv run myassistant models
```

The `doctor` command verifies that Ollama can answer a model-list request and checks whether the configured default model is installed. The `models` command lists installed model names and available metadata. The `chat` command checks that the chosen model is installed before opening the conversation.

Model downloads are intentionally not automatic. Install a model yourself with `ollama pull <model>`; see [MODEL_MANAGEMENT.md](./MODEL_MANAGEMENT.md) for details.

## Local conversation API

The API exposes these local-only endpoints under `/api/v1`:

| Endpoint | Behavior |
|---|---|
| `POST /conversations` | Create an ephemeral conversation with the configured or requested installed model |
| `POST /conversations/{id}/messages` | Submit one user message and receive a Server-Sent Events stream |
| `DELETE /conversations/{id}` | Remove the in-memory session |

The SSE event names are `message.started`, optional `message.retrying`, `message.delta`, `message.completed`, and `message.failed`. Each event's `data` field is JSON. A successful turn is committed to in-memory history; a failed or cancelled turn is not. Concurrent turns on one conversation are rejected with HTTP 409, unknown sessions return HTTP 404, and a model that is not installed returns HTTP 422.

Start the API on loopback only:

```bash
uv run uvicorn myassistant.api.app:app --reload --host 127.0.0.1 --port 8000
```

The API includes transport-level client-disconnect tests, bearer authentication for versioned endpoints, Host and Origin checks, and request-body limits. Keep it bound to loopback.

## Next steps

The next engine increment is to formalize client-facing generation status and diagnostics as the interface grows.
