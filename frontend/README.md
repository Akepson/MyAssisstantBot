# Frontend workspace

This directory contains the React + TypeScript interface for the local-first workspace.

## Requirements

- Node.js 22.12 or newer
- npm 10 or newer

## Commands

    npm ci
    npm run dev
    npm run build
    npm test

Start the backend from a second terminal at the repository root with `uv run myassistant serve`. The Vite development server proxies the health and API routes to `http://127.0.0.1:8000`.

The Vite development and preview servers bind to `127.0.0.1`. Production assets use relative paths and are written to `dist/`.

After the user enters the local bearer token, the React client reads the model catalogue, conversation list, privacy settings, and approved long-term memories from the authenticated local API. The workspace supports transcript navigation, SSE streaming, retry status, explicit cancellation, conversation rename and individual/all JSON export. The privacy view supports switching between ephemeral and SQLite-backed local history, irreversible local-history deletion, memory creation and editing with explicit consent, individual and full memory deletion, and versioned memory export.

The bearer token and current view remain in React memory only; the client does not use localStorage, sessionStorage, or cookies. Memory is never created automatically. The interface displays consent provenance and warns against storing passwords, API keys, or highly sensitive information. SQLite history is not encrypted by Akepson; users should rely on operating-system disk encryption.

The existing FastAPI browser client remains available during the shared-interface migration. The SSE parser tests use Node's built-in test runner and Node's experimental TypeScript type stripping; no separate frontend test framework is installed.
