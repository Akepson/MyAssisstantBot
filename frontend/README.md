# Frontend workspace

This directory contains the initial React + TypeScript interface scaffold.

## Requirements

- Node.js 22.12 or newer
- npm 10 or newer

## Commands

    npm ci
    npm run dev

Start the backend from a second terminal at the repository root with `uv run myassistant serve`. The Vite development server proxies the health and API routes to `http://127.0.0.1:8000`.
    npm run build
    npm test

The Vite development and preview servers bind to `127.0.0.1`. Production assets use relative paths and are written to `dist/`.

The React client checks the unauthenticated `/health` route and, after the user enters the local bearer token, reads `/api/v1/models` and the process-local conversation list. It supports creating a conversation on first send, opening and deleting conversations, rendering named SSE events, and stopping an active request. The token is retained only in React memory. Settings, local-history controls, memory management, richer transcript export/rename actions, and Tauri integration are not implemented here yet. The existing FastAPI browser client remains available during migration.

The SSE parser tests use Node's built-in test runner and Node's experimental TypeScript type stripping; no separate frontend test framework is installed.
