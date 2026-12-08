# Security policy

MyAssisstantBot is still in early development, and its security model is evolving alongside the product.

## Reporting a vulnerability

Please do not publish an exploitable vulnerability in a public issue or pull request. Use GitHub's **Report a vulnerability** option in the repository's Security tab so the maintainers can review it privately.

Include the affected component, the conditions needed to reproduce the issue, its likely impact, and (when possible) a minimal proof of concept. Please avoid including real credentials, private conversations, or personal documents in the report.

## Current security boundaries

- The intended default is a local service bound to `127.0.0.1`.
- The API accepts only `127.0.0.1` and `localhost` Host values.
- State-changing browser requests carrying an `Origin` header must match the request origin; cross-origin and `null` origins are rejected.
- Every `/api/v1` route requires a bearer token, including requests without an `Origin` header. `/health`, the root browser page, and static assets remain public.
- When no token is configured, a cryptographically random temporary token is generated at startup and printed once to the server terminal. It rotates at restart. A stable token can be configured through `MYASSISTANT_API_TOKEN` in the ignored `.env` file.
- The browser holds the token only in active page memory and does not use persistent browser storage.
- The token protects local API routes from clients that do not possess it. It is not a substitute for OS account isolation, and it does not make non-loopback network exposure safe.
- HTTP request bodies are capped at 256 KiB by default, including requests without a `Content-Length` header.
- At most two model generations run concurrently by default; additional turns wait for an available slot.
- Disconnecting a streamed response closes the provider iterator and releases the active conversation turn.
- Remote access is not a supported production feature yet.
- Conversation persistence is intended to be opt-in; the current foundation does not store conversations.
- Tool execution and arbitrary command execution are not implemented.
- Do not use this early-development project to handle sensitive information that requires a production security guarantee.

These notes describe the current intended boundaries, not a claim that the application has completed a formal security audit.
