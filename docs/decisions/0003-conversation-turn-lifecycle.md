# ADR 0003: Commit conversation messages only after a completed turn

- **Status:** Accepted
- **Date:** 2026-12-06

## Context

The assistant streams partial output. A model request can finish successfully, fail after producing partial text, time out, or be cancelled by the user. If the CLI simply appends messages to a list as input arrives, an unfinished user request can accidentally remain in the next model context.

The same behavior must be shared by future API, desktop, and web clients. It should not be reimplemented independently in each interface.

## Decision

Use an in-memory `Conversation` aggregate to own committed message history and track at most one active `Turn`.

A turn starts with a user message and moves through one of these states:

- `streaming`
- `completed`
- `failed`
- `cancelled`

The user message is included in the provider request while the turn is active, but is not added to committed conversation history yet. The user and assistant messages are committed together only after a `StreamCompleted` event. Failed and cancelled turns remain available as in-memory turn metadata, while their unfinished message is excluded from subsequent context.

The aggregate remains storage-agnostic. It does not write conversation content to disk.

## Consequences

- The CLI and future API use the same conversation lifecycle rules.
- Failed or cancelled prompts are not silently replayed in later model requests.
- A conversation can have only one active turn at a time.
- Turn metadata is available for future UI status indicators and diagnostics.
- The current implementation is ephemeral; durable history remains a separate opt-in feature.
- Retry policies and reconnect behavior are separate application concerns and are not implied by this decision.

## Revisit this decision when

The API introduces concurrent requests, background jobs, or resumable streams. At that point, the aggregate's single-active-turn rule and turn ownership must be reviewed together with idempotency and client-disconnection behavior.
