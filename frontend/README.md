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

The Vite development and preview servers bind to `127.0.0.1`. Production assets use relative paths and are written to `dist/`.

The scaffold checks the unauthenticated `/health` route and, after the user enters the local bearer token, reads the installed-model catalogue from `/api/v1/models`. The token is retained only in React memory. Conversation streaming, history, memory, settings, and Tauri integration are not implemented here yet. The existing browser client under `src/myassistant/web/` remains the working interface during migration.
