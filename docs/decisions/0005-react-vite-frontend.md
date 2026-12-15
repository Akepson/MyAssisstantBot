# ADR 0005: Use Vite for the shared React frontend

- **Status:** Accepted
- **Date:** 2026-12-15

## Context

The desktop and web clients are intended to share one React + TypeScript interface and the existing versioned FastAPI API. The desktop shell must be able to load a static frontend bundle locally without relying on a hosted development server or a root-relative asset path.

The existing browser client is served directly by FastAPI and remains useful while the replacement interface is built incrementally.

## Decision

Use Vite as the frontend build and development tool.

- Keep frontend source and its npm lockfile in the top-level `frontend/` directory, separate from the Python package.
- Pin direct npm dependencies and commit `package-lock.json`; CI uses `npm ci` and runs the production build.
- Configure Vite with a relative base path (`./`) so generated asset URLs work when loaded from a local Tauri bundle.
- Bind the development and preview servers to `127.0.0.1`; do not expose them to the local network by default.
- Keep the existing FastAPI-served browser interface until the React client implements its current workflows and is verified against the API contract.
- Keep backend behavior in Python. The React application consumes the HTTP and SSE API rather than duplicating conversation, privacy, or provider logic.

## Consequences

- Web and desktop can share frontend components and API client code.
- A static production build can later be embedded in Tauri without a separate hosted frontend.
- npm dependency updates must include a reviewed lockfile change.
- The initial workspace checks local API health and reads the authenticated model catalogue. Conversation workflows, settings, Tauri lifecycle management, and packaging remain separate deliverables.

## References

- [Vite guide](https://vite.dev/guide/)
- [Tauri frontend configuration](https://v2.tauri.app/start/frontend/)
