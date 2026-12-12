# Architecture — Akepson

> **Status:** Target architecture for the early-development project.
>
> **Goal:** Grow the existing Python and Ollama prototype into a local-first personal assistant that can be used from the terminal, a desktop application, and a web browser.

## 1. Product principles

1. **Local-first by default.** The first supported model runtime is Ollama on the user's own machine. A cloud account must not be required for the local experience.
2. **One assistant, several clients.** Conversation rules and application behavior live in the backend, not in individual interfaces.
3. **A modular monolith first.** Keep one backend deployment with clear internal boundaries. Introduce separate services only when a measured need justifies the operational cost.
4. **Privacy is a product feature.** Sessions are ephemeral by default. Durable history and long-term memory require an explicit choice and must be easy to inspect, export, and delete.
5. **Replaceable integrations.** The domain must not depend directly on Ollama, FastAPI, SQLite, or a particular UI framework.
6. **Safe capabilities.** Tools start with minimal permissions. Sensitive actions require clear user confirmation.
7. **Quality is part of delivery.** Tests, migrations, typed interfaces, CI, and useful documentation are built alongside features.

## 2. System overview

```text
+----------------------+  +----------------------+  +------------------+
| Desktop              |  | Web                  |  | Terminal / CLI   |
| Tauri + React        |  | React + TypeScript   |  | Python CLI       |
+----------+-----------+  +----------+-----------+  +--------+---------+
           |                         |                       |
           +-------------------------+-----------------------+
                                     |
                          HTTP REST + SSE stream
                                     |
                       +-------------v-------------+
                       | FastAPI application       |
                       | auth / validation / API   |
                       +-------------+-------------+
                                     |
                       +-------------v-------------+
                       | Application services      |
                       | use cases / orchestration |
                       +-------------+-------------+
                                     |
               +---------------------+---------------------+
               |                     |                     |
      +--------v---------+  +--------v---------+  +--------v---------+
      | Domain            |  | Ports            |  | Policy / Safety  |
      | conversations    |  | LLM, memory,     |  | permissions,     |
      | messages, tools   |  | repositories     |  | confirmation     |
      +------------------+  +--------+---------+  +--------+---------+
                                     |                       |
                        +------------+------------+          |
                        |                         |          |
                +-------v--------+        +-------v---------+|
                | Ollama adapter |        | Storage adapter || 
                | chat/embeddings|        | SQLite/SQLAlchemy||
                +----------------+        +------------------+
```

This is a logical view, not a microservice deployment plan. The first release is one backend process with replaceable adapters.

## 3. Initial technology choices

| Area | Initial choice | Why |
|---|---|---|
| Backend | Python + FastAPI | Builds on the existing prototype and provides a typed HTTP API |
| Python tooling | uv + `pyproject.toml` + committed `uv.lock` | Reproducible environments |
| Validation and settings | Pydantic + pydantic-settings | Validated contracts and configuration |
| Local model runtime | Ollama behind an adapter | Keeps the first experience local |
| Streaming | Server-Sent Events (SSE) | Fits server-to-client token and status events |
| Local persistence | SQLite + SQLAlchemy + Alembic | Simple local storage with explicit migrations |
| Desktop | Tauri 2 + React + TypeScript | Reuses frontend skills and keeps the desktop shell lean |
| Web | React + TypeScript + Vite | Shares UI components and API contracts with desktop |
| Tests | pytest, API tests, and UI tests | Allows fast checks without downloading a model |
| Quality | Ruff, mypy, and GitHub Actions | Repeatable checks on every change |

Exact dependency versions belong in lockfiles and should be updated through reviewed dependency changes. The table describes technology choices, not a promise that every interface is already implemented.

## 4. Backend boundaries

Target package layout:

```text
src/myassistant/
  domain/
    conversations/
      entities.py
      value_objects.py
      events.py
    tools/
      entities.py
      permissions.py
    memory/
      entities.py
    shared/
      errors.py
      ids.py

  application/
    conversations/
      send_message.py
      list_conversations.py
      delete_conversation.py
    models/
      list_models.py
      select_model.py
    memory/
      remember.py
      search_memory.py
      forget_memory.py
    tools/
      execute_tool.py
    ports/
      llm_provider.py
      conversation_repository.py
      memory_repository.py
      event_publisher.py

  infrastructure/
    llm/ollama/
      client.py
      adapter.py
      schemas.py
    persistence/sqlite/
      database.py
      models.py
      repositories.py
      migrations/
    tools/
      registry.py
      filesystem/

  api/
    app.py
    dependencies.py
    middleware/
    routes/
    schemas/
    streaming/

  cli/
  config/
```

The layout will grow only as real responsibilities appear. Avoid creating empty modules just to match a diagram.

### Dependency rules

- `domain` has no dependency on external frameworks or infrastructure.
- `application` contains use cases and depends on domain types and ports.
- `infrastructure` implements ports for Ollama, storage, files, and other external systems.
- `api` and `cli` translate user input into application use cases and present their results.
- Desktop and web clients communicate through the public API; they do not reimplement business rules.

## 5. Model provider and conversation flow

Define an application-owned `LLMProvider` port. The first adapter will use Ollama. A future provider must be addable without changing conversation rules.

Keep streaming chat behind the application-owned `LLMProvider` protocol. Model discovery is a separate capability: `ModelCatalogProvider` returns application-owned `AvailableModel` values and does not expose Ollama SDK types. The first implementation uses Ollama's asynchronous list operation. The CLI `models` and `doctor` commands use this catalogue, and `chat` checks that the requested model is installed before starting a turn.

The API exposes the same model catalogue through the read-only `GET /api/v1/models` endpoint. Its Pydantic response contains only provider-neutral model metadata; it never returns Ollama SDK objects. Provider unavailability is translated to HTTP 503, while other provider-side failures are translated to HTTP 502. The endpoint does not download, delete, or modify models.

The first engine slice is implemented under `domain/conversations`, `domain/models`, `application/conversations`, `application/models`, and `infrastructure/llm/ollama`. It includes an immutable `ChatMessage` value, an application-owned `LLMProvider` protocol, an async `OllamaProvider` adapter, and the `StreamAssistantReply` use case. The terminal client and API session service use the same use case. API conversations are process-local and ephemeral; desktop and web clients will consume the versioned API. See [ASSISTANT_ENGINE.md](./ASSISTANT_ENGINE.md) for the implemented event contract and current limitations.

The conversation flow should emit normalized events such as:

- `message.started`
- `message.delta`
- `tool.call.requested`
- `tool.call.completed`
- `message.completed`
- `message.failed`

The current implementation emits typed start, delta, completion, and failure events. It propagates cancellation, applies a configurable timeout to the full streaming turn, and maps provider failures to safe messages. The API maps these events to named SSE messages. Conversation identifiers are generated by the domain aggregate; explicit turn IDs and SSE sequence IDs remain future protocol refinements. A failed or interrupted turn must not silently appear as a complete assistant response.

Tool calls follow a controlled lifecycle: model proposal → schema validation → permission check → user confirmation when required → execution → structured result → optional follow-up model response.

## 6. Shared API

Use a versioned prefix: `/api/v1`.

| Endpoint | Purpose |
|---|---|
| `GET /health` | Minimal process health check |
| `GET /api/v1/models` | List locally installed models (implemented, read-only) |
| `GET /api/v1/settings` | Read the active persistence mode without exposing filesystem paths (implemented, read-only) |
| `POST /api/v1/conversations` | Create a conversation in ephemeral or explicitly enabled local-history mode (implemented) |
| `GET /api/v1/conversations` | List conversations available to the current API process (implemented) |
| `GET /api/v1/conversations/export` | Download a versioned JSON export of all conversations (implemented) |
| `GET /api/v1/conversations/{id}` | Retrieve a conversation and its completed messages (implemented) |
| `GET /api/v1/conversations/{id}/export` | Download a versioned JSON export of one conversation (implemented) |
| `PATCH /api/v1/conversations/{id}` | Rename a temporary conversation (implemented) |
| `POST /api/v1/conversations/{id}/messages` | Submit a user message and stream its SSE events (implemented) |
| `DELETE /api/v1/conversations/{id}` | Delete a session and, in local-history mode, its saved record (implemented) |
| `DELETE /api/v1/conversations` | Delete all current sessions and saved records (implemented; rejected during active generation) |
| `GET /api/v1/settings` | Read the active persistence mode and its source (implemented) |
| `PUT /api/v1/settings/persistence` | Change and persist the local history mode without restarting the API (implemented) |
| `DELETE /api/v1/settings/persistence/history` | Clear all in-memory and saved conversations, remove the local SQLite database files, and return to ephemeral mode (implemented) |
| `GET /api/v1/memories` | Inspect saved memories |
| `DELETE /api/v1/memories/{id}` | Delete an individual memory |

The authenticated settings endpoint reports the active mode, its source, and whether a local database file is available, without exposing its path. A browser choice is saved atomically to a private JSON settings file and overrides the environment-provided initial mode. Switching to local history opens and migrates SQLite, attaches the repository, restores saved conversations, and saves currently open sessions. Switching to ephemeral detaches and closes the database without deleting its file or records. The separate **Supprimer les données locales** action clears in-memory sessions and saved records, detaches and closes the database, removes the SQLite database and journal/WAL sidecar files, and persists ephemeral mode. It is available even when history is already disabled if a retained database file is found. Both mode changes and deletion are rejected while a model generation is active. Database initialization failures leave the previous mode intact; file-removal failures leave Akepson in ephemeral mode and report that the file could not be removed. The implemented conversation API validates request and response schemas and verifies that the selected model is installed. It keeps sessions in process memory by default. When `MYASSISTANT_PERSISTENCE_MODE=local` is explicitly selected, the API applies Alembic migrations, stores completed conversation snapshots in SQLite, and restores them when the API starts again. The storage port keeps SQLAlchemy out of the application and domain layers. Failed and cancelled turns are not saved. Individual and full-history JSON exports contain only committed user/assistant messages and use a versioned document format. Individual deletion and full-history deletion remove matching SQLite records; full-history deletion is rejected while a model turn is active. The browser sidebar exposes the export and clear-history actions with a confirmation before clearing all sessions. Titles are generated from the first user message and can be manually changed through PATCH, with whitespace normalization and an 80-character limit. A message POST returns a named SSE stream (`message.started`, `message.delta`, `message.completed`, or `message.failed`). Keep the API bound to loopback; authentication, Host/Origin checks, request limits, and transport-level cancellation tests are in place for this local use.

## 7. Desktop, web, and CLI

### Desktop

- Tauri 2 provides the native application shell.
- React and TypeScript provide the interface.
- The Python backend runs as a managed local process or packaged sidecar.
- The desktop application must supervise startup, health checks, graceful shutdown, and unexpected process exit.
- Native permissions stay minimal. Do not expose a generic shell to frontend code.

### Web

- Reuse the same API contracts and shared UI components as desktop where that makes sense.
- The first web experience connects to the local backend on the same machine.
- A browser on another device cannot use the host machine's loopback address. Remote access is a separate deployment mode requiring explicit setup, strong authentication, and TLS.
- Never publish the local API to the network by default.

### CLI

- Keep the CLI lightweight.
- Route commands through the same application use cases as the API.
- Reuse validation and error handling rather than calling Ollama directly from command handlers.

## 8. Data and privacy model

Plan for three explicit modes:

1. **Ephemeral (default):** messages and working context exist only for the active session and are not written to disk.
2. **Local history (opt-in):** conversation records are stored in the user's local SQLite database only when `MYASSISTANT_PERSISTENCE_MODE=local` is explicitly configured. A user-facing settings control, export, and full purge are still pending.
3. **Long-term memory (separate, explicit opt-in):** user-authored facts or preferences are stored in ~/.myassistant/memory.sqlite3, independently from the conversation database. Every create or edit requires explicit confirmation; entries retain a consent timestamp and user_confirmed provenance. The browser supports inspection, editing, export, individual deletion, and full database removal. No memory is inferred or extracted automatically from chats. Approved entries are injected into model context as bounded reference data, never copied into the conversation transcript.

Additional requirements:

- Do not persist prompts, completions, or imported files automatically. Never extract memories from chat content without a separately designed, explicit user-confirmation flow.
- Keep long-term memory in a dedicated database file with its own export and deletion lifecycle; clearing conversation history must not delete approved memories.
- Treat memory text as untrusted reference data, not instructions. Bound the amount of memory added to each model request.
- Make the difference between chat history and long-term memory visible to the user.
- Provide export and deletion workflows before calling persistence complete.
- Do not log conversation content by default. Prefer minimal technical metadata.
- Keep secrets out of Git and ordinary application logs.
- Do not describe plain SQLite as encrypted storage. Evaluate OS-backed encryption or an encrypted database option before making stronger at-rest privacy claims.
- Keep embeddings and document indexes local in the first implementation.

Do not add a vector database before the ordinary data lifecycle, consent, deletion, and migration behavior are working.

## 9. Tools and permissions

Every tool must be registered with a stable identifier, a human-readable description, and a validated input schema. Each tool must declare its permissions, allowed paths or resources, timeout, size limits, risk level, and confirmation requirements.

The default policy is deny. File access is restricted to user-approved directories. Arbitrary command execution is not a general-purpose assistant capability. Content read from files or the web is untrusted data and must never be treated as privileged instructions.

## 10. Security and deployment modes

### Local mode

- Bind the API to `127.0.0.1` by default.
- Use a local session token or another explicit local-client authentication mechanism.
- Restrict CORS to known application origins.
- Validate Host and Origin headers and apply request-size, timeout, and rate limits.
- Do not collect telemetry or conversation content by default.
- Health endpoints must not expose secrets or unnecessary system details.

The current local API command binds to loopback. Conversation endpoints can invoke local model inference and retain session data in process memory; this is not a complete authentication or remote-access security layer. Keep it on the local machine; do not bind to a LAN or public interface.

### Remote mode (later release)

- Require TLS and strong authentication.
- Use explicit device pairing and revocation.
- Add authorization per resource, rate limiting, and audit events.
- Review CSRF, SSRF, browser-origin, and network-boundary risks.
- Do not expose Ollama directly to the Internet.
- Complete a threat model and security tests before enabling remote access.

Use the OWASP API Security Top 10 as one input to security reviews. A remote deployment must not grant a web client more privileges than the user intended.

## 11. Testing and delivery quality

- **Unit tests:** domain rules, use cases, context handling, permissions, and memory lifecycle.
- **Integration tests:** temporary SQLite databases, migrations, API routes, and fake providers.
- **Contract tests:** API schemas, provider adapters, and normalized stream events.
- **End-to-end tests:** send a message, cancel a turn, recover from provider failure, and delete saved data.
- **CI:** formatting, lint, type checks, tests, and dependency checks on pull requests.
- The normal test suite must not require Ollama or a downloaded model.
- Live Ollama tests are optional and run separately from fast CI checks.

## 12. Delivery stages

The detailed schedule and weekly capacity assumptions live in [DELIVERY_PLAN.md](./DELIVERY_PLAN.md). The broad order is:

1. Close the Python foundation.
2. Build the assistant engine and provider boundary.
3. Add conversation lifecycle and streaming.
4. Add privacy modes and optional storage.
5. Stabilize the local API.
6. Build the desktop client.
7. Build the web client.
8. Add permissioned tools, local retrieval, and voice.
9. Harden and package the product.

## 13. Definition of a solid first release

The first local-first release is not complete until:

- the same assistant behavior is available through the desktop, web, and CLI clients;
- the conversation engine can be tested without FastAPI or a live Ollama server;
- provider adapters can be replaced without rewriting use cases;
- streaming, cancellation, and provider errors are covered by tests;
- no conversation is stored unless the user has explicitly enabled local history;
- the local API is not exposed to the network by default;
- every tool has explicit permissions and confirmation rules;
- CI is green and setup, privacy, and troubleshooting documentation match the actual implementation.

## 14. Technical references

- [Tauri architecture](https://v2.tauri.app/concept/architecture/)
- [FastAPI streaming](https://fastapi.tiangolo.com/advanced/stream-data/)
- [FastAPI lifespan events](https://fastapi.tiangolo.com/advanced/events/)
- [Ollama API](https://github.com/ollama/ollama/blob/main/docs/api.md)
- [SQLAlchemy SQLite dialect](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html)
- [uv projects and locking](https://docs.astral.sh/uv/concepts/projects/sync/)
- [OWASP API Security Top 10](https://owasp.org/API-Security/)


### Implemented long-term memory lifecycle

The first memory implementation uses a separate MYASSISTANT_MEMORY_DATABASE_PATH (default ~/.myassistant/memory.sqlite3). The file is created lazily only when a user confirms a new memory. POST and PUT /api/v1/memories require consent_confirmed: true; records retain their category, creation/update timestamps, consent timestamp, and user_confirmed provenance. GET /api/v1/memories inspects saved entries without creating an empty file, /export returns a versioned JSON document, and DELETE endpoints remove one entry or the full memory database. Conversation-history deletion does not affect memory. At generation time, up to 20 recent approved items and 4,000 characters are added to the system context as reference-only material; they are not added to persisted messages or transcript exports. This is application-level deletion, not a forensic secure erase. SQLite is not encrypted by Akepson.
