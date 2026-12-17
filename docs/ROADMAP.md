# Roadmap — Akepson

This roadmap follows the local-first design in [ARCHITECTURE.md](./ARCHITECTURE.md). The phases are ordered by dependency. Some documentation and interface work can overlap, but a phase only closes when its acceptance checks are met.

For the time estimate, weekly cadence, and release boundaries, see [DELIVERY_PLAN.md](./DELIVERY_PLAN.md).

## Phase 0 — Repository foundation

- [x] Add a Python package under `src/myassistant`.
- [x] Declare the project in `pyproject.toml`.
- [x] Add typed settings and startup validation.
- [x] Add a minimal logging setup that does not log conversation content.
- [x] Add Ruff, mypy, pytest, and GitHub Actions.
- [x] Add `.gitignore`, a safe environment example, and a development guide.
- [x] Keep the original `MyBot.py` prototype intact during the migration.
- [x] Generate and commit `uv.lock` so local development and CI use the same resolved dependency set.
- [x] Run the setup instructions on the primary development machine and record any OS-specific notes.

**Current result:** the Python package, CLI status command, FastAPI health endpoint, and initial tests are in place. GitHub Actions has passed on Python 3.12, 3.13, 3.14, and 3.15. A committed `uv.lock` now fixes the resolved dependency set for Python 3.12–3.15, and CI installs with `uv sync --locked --group dev`. The developer-machine setup and smoke test completed on macOS with Python 3.15.2; `uv sync --locked --group dev` succeeded and all 121 tests passed in a clean environment.

## Phase 1 — Assistant engine and provider boundary

- [x] Add immutable `ChatMessage` and `MessageRole` domain types.
- [x] Define the application-owned `LLMProvider` port.
- [x] Implement the asynchronous Ollama adapter behind that port.
- [x] Normalize provider output into typed start, delta, completion, and failure events.
- [x] Add a configurable message-count context bound and preserve the first system instruction.
- [x] Propagate cancellation and map provider errors to safe application errors.
- [x] Add fake providers and adapter tests so unit tests do not need a running model.
- [x] Add an interactive CLI chat command that uses the shared application use case.
- [x] Add a separate provider-neutral model catalogue and local Ollama discovery.
- [x] Add explicit Conversation and Turn lifecycle entities with completed, failed, and cancelled states.
- [x] Add a configurable request timeout with a safe failure event.
- [x] Add model-aware token budgeting.

**Current result:** the provider-neutral streaming use case, Ollama adapter, interactive CLI, and read-only installed-model catalogue are implemented and covered by tests. Context selection preserves the system instruction and latest user message while applying both a message-count ceiling and a model-aware estimated-token budget. Ollama model metadata supplies the context window where available; requests cap that window and reserve output tokens. Metadata failures use a conservative fallback. Conversation and Turn lifecycle state, timeout, cancellation, provider errors, and model discovery are covered by unit tests.

## Phase 2 — Conversation lifecycle

- [x] Implement in-memory session creation and turn lifecycle through the Conversation aggregate.
- [x] Handle interrupted turns and provider failures without committing incomplete messages.
- [x] Add a documented message-count context limit and trimming strategy.
- [x] Add deterministic tests for stream events, cancellation, and turn state transitions.
- [x] Keep CLI behavior on the shared application layer and Conversation aggregate.
- [x] Add retry policies and reconnect behavior.

**Current result:** the CLI and API share bounded retry behavior for transient Ollama failures before the first output delta. The engine uses exponential backoff within the overall request timeout, never restarts after partial output, and propagates cancellation during backoff. SSE clients receive a retry event. The browser detects streams that end without a terminal event and restores the original user draft for deliberate resubmission rather than replaying a potentially accepted POST.

## Phase 3 — Local API

- [x] Build FastAPI routes around application use cases for the installed-model catalogue and ephemeral conversations.
- [x] Version public routes under `/api/v1`.
- [x] Implement normalized Server-Sent Events for assistant start, delta, completion, and failure events.
- [x] Restrict Host headers to the loopback names `127.0.0.1` and `localhost`.
- [x] Reject cross-origin state-changing requests while retaining same-origin browser and no-Origin CLI requests.
- [x] Enforce a configurable HTTP request-body size limit, including chunked bodies.
- [x] Bound simultaneous model generations with a configurable in-process limit.
- [x] Require a bearer token for all versioned API routes, with an ephemeral startup token by default.
- [x] List temporary conversations and retrieve their completed message history.
- [x] Keep the local server bound to loopback by default through the supported CLI launch command.
- [x] Add API contract tests for model selection, session lifecycle, context retention, failures, and interrupted turns.
- [x] Serve an initial same-origin browser chat client from FastAPI without introducing a separate frontend build service.
- [x] Verify cancellation at the ASGI transport boundary and confirm provider-stream cleanup.

**Exit criteria:** a documented API can serve multiple interfaces without exposing the local service to the network by default.

**Current result:** model discovery and ephemeral conversation endpoints are implemented under `/api/v1`. Conversation messages stream as named SSE events, successful turns are retained only in process memory, and failed/cancelled turns are not committed. The browser client exercises the model catalogue, ephemeral conversation creation, authenticated conversation listing, transcript retrieval, generated and manually editable titles, individual session deletion, SSE rendering, and fetch cancellation. The sidebar can reopen existing sessions; starting a new discussion preserves previous sessions. Host allow-listing, same-origin checks, request-body limits, bearer authentication, and bounded concurrent model generations are implemented with safe defaults. A transport-disconnect test confirms provider-stream closure and cancelled-turn cleanup. The supported `myassistant serve` command binds Uvicorn to `127.0.0.1` and exposes no host override, keeping the documented launch path local-only.

## Phase 4 — Privacy and local data

- [x] Keep ephemeral sessions as the default behavior.
- [x] Add SQLite models and Alembic migrations for opt-in local history.
- [x] Enable local history only through an explicit `MYASSISTANT_PERSISTENCE_MODE=local` setting.
- [x] Restore saved conversations after API restart and delete saved records with their conversation.
- [x] Add user-facing controls for enabling and disabling persistence, with a durable local preference and safe live SQLite lifecycle.
- [x] Implement individual and full-history conversation export.
- [x] Implement full-history deletion, including all saved SQLite conversation records.
- [x] Add a confirmed control to remove the SQLite database and sidecars and return to ephemeral mode.
- [x] Define long-term memory separately from raw chat history.
- [x] Add tests proving that disabled persistence does not create a database or write conversation content.

**Current result:** local history is explicitly opt-in and SQLite-backed. The browser can export one conversation or the full history as versioned JSON, and can clear all current and saved conversation records after confirmation. The API rejects a full purge while any model generation is active. The browser can now enable or disable SQLite history without restarting the API. The choice is saved in a private settings file, and existing database records are retained when history is disabled. Switching is blocked during an active generation. The browser can also remove the SQLite database and its sidecar files entirely, clearing all current conversations and returning the setting to ephemeral mode. This is an application-level file deletion, not a forensic secure erase. Long-term memory now lives in a separate SQLite file and is never extracted automatically from conversations. Users add and confirm each item, can inspect, edit, export, and delete entries, and can purge the memory database independently. Approved entries are supplied to future model turns as bounded reference context but are not added to conversation transcripts. The UI warns users not to store passwords, API keys, or highly sensitive information.

**Exit criteria:** users can understand what is stored, choose whether to store it, export it, and remove it.

## Phase 5 — Desktop application

- [x] Establish the React + TypeScript workspace, commit the npm lockfile, and add its production build to CI.
- [x] Connect the React shell to API health and the authenticated local model catalogue, keeping the bearer token in memory only.
- [x] Add a conversation sidebar, transcript navigation, SSE response streaming, backend retry status, and explicit request cancellation.
- [x] Add local-history and memory settings, conversation export/rename, and parity with the existing browser client.
- [ ] Build the shared React and TypeScript interface.
- [x] Integrate a Tauri 2 desktop development shell around the shared React interface.
- [x] Start the Python API on a free loopback port, pass an in-memory token over Tauri IPC, verify readiness, and stop the process on application exit (developer builds).
- [x] Add desktop runtime connection status, model selection, conversations, and privacy settings through the shared React interface.
- [x] Provide an authenticated, user-initiated redacted diagnostics export.
- [x] Implement graceful shutdown with a forced-stop fallback.
- [x] Package and test on the first supported desktop operating system (Apple Silicon macOS).

**Current result:** the React + TypeScript workspace is scaffolded with Vite, a reusable application shell, a committed npm lockfile, and a production build check in CI. The existing FastAPI browser client remains unchanged. The React interface checks API health, reads installed models, lists and opens conversations, creates a conversation on first send, renders streamed SSE responses and retry status, and supports explicit cancellation. It now also supports conversation rename and individual/all JSON export, live switching between ephemeral and SQLite-backed history, confirmed deletion of the local history database, and a separate long-term-memory manager with explicit consent, visible provenance, editing, export, and individual/full deletion. The token remains in page memory only. An interrupted stream restores its draft for deliberate resubmission rather than replaying automatically. The Tauri 2 developer shell starts the Python API directly from the project virtual environment on an available loopback port, verifies readiness with a fresh process token, connects the shared React application over a restricted Tauri-origin CORS allow-list, and sends a graceful shutdown signal on exit with a forced-stop fallback. A macOS release path builds a standalone PyInstaller backend sidecar from the locked Python dependencies and bundles it with the native app and DMG. The Apple Silicon DMG (28.57 MiB) has been built locally, installed, and smoke-tested by the maintainer: the installed app starts its bundled backend, answers local-model chat requests, creates and reopens conversations, and works after relaunch without Vite, the repository virtual environment, or the source checkout. Release builds use `~/.myassistant/` as their working/configuration directory; developer builds continue to use the repository `.env`. The first tested package is unsigned. An authenticated, user-initiated diagnostics export now reports only coarse runtime/configuration details and provider availability; it excludes chat and memory contents, tokens, server addresses, local paths, and environment values. It is available only while the API is running and does not yet include startup logs. Signing/notarization, update support, startup log diagnostics, and further platform packaging remain open. The web browser path remains same-origin and the backend token is not persisted by the frontend.

**Exit criteria:** a user can install and run the local desktop app, chat with a local model, and manage privacy settings.

## Phase 6 — Web application

- [x] Add an initial responsive chat and local-model selection view using the existing API.
- [x] Add keyboard submission, accessible status feedback, and clear connection/generation errors.
- [x] Document local browser usage and the separate remote-access model.
- [ ] Rework the prototype into reusable UI components shared with the desktop client.
- [x] Add an ephemeral conversation sidebar with generated and manually editable titles, transcript navigation, and per-conversation deletion.
- [ ] Add settings views and richer conversation management.
- [ ] Test browser-origin and authentication boundaries before supporting non-loopback access.

**Current result:** a lightweight same-origin browser prototype is served directly by FastAPI and consumes the existing model and conversation contracts. It streams SSE deltas, can stop an in-flight request, and provides a temporary conversation sidebar with generated and manually editable titles, transcript navigation, and individual deletion. The API owns process-local session state; the browser keeps only its access token and current view in page memory. The React client is being built as the shared replacement in Phase 5, while the current prototype remains available.

**Exit criteria:** the web client uses the same local assistant engine and does not introduce a second implementation of assistant behavior.

## Phase 7 — Advanced assistant capabilities

- [ ] Add a tool registry with schemas, permissions, limits, and confirmations.
- [ ] Add controlled file access to user-approved directories.
- [x] Implement explicit, user-approved long-term memory with provenance, export, and deletion.
- [ ] Add local document search and retrieval after the data lifecycle is stable.
- [ ] Add speech-to-text and text-to-speech through replaceable adapters.
- [ ] Add auditable automations that are disabled until configured.

**Exit criteria:** the assistant can use selected tools safely, explain the permissions involved, and recover cleanly from tool failures.

## Phase 8 — Hardening and distribution

- [ ] Complete a threat model and security review.
- [ ] Add dependency and application security checks.
- [ ] Add backup and restore for user-approved local data.
- [ ] Design a signed update process.
- [ ] Add remote access only with TLS, strong authentication, explicit pairing, and revocation.
- [ ] Publish installation, upgrade, privacy, and troubleshooting guides.

**Exit criteria:** supported builds can be installed, upgraded, diagnosed, and used without weakening the local-first security model.

## Delivery rule

Every phase ends with a focused pull request, a green CI run, updated documentation, and a short note describing what changed and what remains limited. Do not add advanced features to compensate for an untested foundation.
