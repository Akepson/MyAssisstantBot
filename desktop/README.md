# Akepson desktop

Akepson uses a Tauri 2 shell and the shared React interface in `frontend/`. macOS has two launch modes:

- **Developer preview:** `cargo tauri dev` launches the Python API from the repository's `.venv`.
- **Packaged release:** `cargo tauri build` first builds a standalone Python backend sidecar, then bundles it with the native application and the React frontend.

## Requirements

- Node.js 22.12+ and npm 10+
- Rust stable (1.90+) and Cargo
- Tauri 2 system prerequisites for macOS (Xcode Command Line Tools)
- [uv](https://docs.astral.sh/uv/)
- Ollama for model discovery and local inference

The release build uses an isolated `.venv-desktop-build` environment and Python 3.15 by default. It does not replace or modify the developer `.venv`. Set `AKEPSON_PACKAGING_PYTHON` to another supported Python version when needed.

## Prepare and launch the developer preview

From the repository root:

~~~bash
uv sync --locked --group dev
cd frontend
npm ci
cd ../desktop
cargo install tauri-cli --version 2.13.1 --locked
cargo tauri dev
~~~

The Tauri CLI starts Vite from `frontend/` and opens the native Akepson window. The desktop shell then launches the project virtual-environment Python interpreter directly (not through a shell command), starts `myassistant serve` on a free IPv4 loopback port, and waits for an authenticated settings response before connecting the React interface. Before the Rust debug executable is compiled, the Tauri dev hook stages an inert, ignored sidecar placeholder for the current host target; the debug launcher does not execute it and continues to use `.venv`. The release build hook replaces that placeholder with the real PyInstaller backend.

The API token is generated from operating-system randomness for this desktop process, passed to the backend through its environment, and returned to the frontend only through Tauri IPC. It stays in React memory; the desktop bootstrap does not write it to browser storage. The API only accepts the desktop webview origins `tauri://localhost` and `http://tauri.localhost`, plus the loopback Vite origin `http://127.0.0.1:5173` used by the desktop development server, when the launcher sets its private `MYASSISTANT_ALLOW_TAURI_ORIGIN=true` setting. Normal browser-launched API instances keep the stricter same-origin behavior.

On app exit, the Rust process manager sends a graceful shutdown signal, waits briefly, and force-stops the backend only if it does not exit. Developer builds continue to read the ignored repository `.env` from the checkout root; no secrets or user preferences are rewritten.

## Build a macOS app and DMG

From the repository root, install the frontend dependencies once, then run:

~~~bash
cd frontend
npm ci
cd ../desktop
cargo tauri build --bundles dmg
~~~

The configured `beforeBuildCommand` builds the React assets and invokes `desktop/scripts/build-backend.mjs`. That script creates or refreshes the isolated `.venv-desktop-build` using the committed `uv.lock`, installs pinned PyInstaller 6.22.3 into that isolated environment, builds a one-file console executable from `desktop/backend_entry.py`, checks that the executable starts, and stages it under the Rust host target triple in `desktop/src-tauri/binaries/`. Tauri then embeds that executable as `myassistant-backend` beside the application executable in the app bundle.

Builds are native to the Mac architecture used for the build (for example, `aarch64-apple-darwin` on Apple Silicon or `x86_64-apple-darwin` on Intel). PyInstaller is not a cross-compiler; build separately on each architecture you intend to distribute.

## Packaged runtime and local data

Release builds launch the bundled sidecar directly, without requiring the user to install Python, uv, Node.js, Rust, or the project source checkout. The API still binds exclusively to `127.0.0.1`, uses a free port, receives a freshly generated in-memory bearer token, and must pass the authenticated readiness probe before the UI connects.

Packaged builds use `~/.myassistant/` as their working and local-data directory. Optional release configuration can be placed in `~/.myassistant/.env`; this is separate from the ignored repository `.env` used during developer runs. The application does not create, overwrite, or migrate either `.env` file. SQLite history, memory, and preferences continue to use their existing paths under `~/.myassistant/`.

The Tauri sidecar is generated locally and ignored by Git. It is not committed to the repository. The build remains unsigned and is intended for local validation; signing, Apple notarization, automatic updates, and broader platform support are not included yet.

## Redacted support diagnostics

The authenticated settings view can export an on-demand JSON diagnostics report while the local API is running. It includes the Akepson and Python versions, operating-system family (not the OS release or machine name), runtime environment, active persistence mode, configured default model, and whether the local model provider responds (with a model count when available).

The report deliberately excludes conversation transcripts, approved memory contents, bearer tokens, environment-variable values, server addresses, and local filesystem paths. Provider exception text is not copied into the report. The report is created only after the user selects **Export diagnostics**; it is not uploaded automatically. It currently does not contain startup logs or stack traces, so it cannot yet diagnose a backend that fails before the API becomes available.

## macOS packaged-app smoke test

The Apple Silicon macOS DMG was built locally and installed. The installed application was launched from Applications and verified by the project maintainer to start the bundled backend, answer local-model chat requests, create and reopen conversations, and work again after closing and relaunching the app without starting Vite, the repository virtual environment, or the development command. The first tested package is unsigned; Gatekeeper signing and Apple notarization remain release-readiness work.
