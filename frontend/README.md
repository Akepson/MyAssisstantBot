# Frontend workspace

This directory contains the initial React + TypeScript interface scaffold.

## Requirements

- Node.js 22.12 or newer
- npm 10 or newer

## Commands

    npm ci
    npm run dev
    npm run build

The Vite development and preview servers bind to `127.0.0.1`. Production assets use relative paths and are written to `dist/`.

This scaffold is not yet wired to the FastAPI API or the Tauri shell. The existing browser client under `src/myassistant/web/` remains the working interface during migration.
