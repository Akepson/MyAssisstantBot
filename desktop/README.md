# Akepson desktop preview

The Tauri 2 shell reuses the React interface in `frontend/`. This first desktop runtime is a **developer preview**: it launches the Python API from the repository's `.venv`, binds it to an available IPv4 loopback port, and stops the process when the desktop application exits.

## Requirements

- Node.js 22.12+ and npm 10+
- Rust stable and Cargo
- Tauri 2 system prerequisites for your operating system
- Python 3.12–3.15 and [uv](https://docs.astral.sh/uv/)
- Ollama for model discovery and local inference

On Linux, install the Tauri WebKit/GTK build prerequisites listed in the [Tauri setup guide](https://v2.tauri.app/start/prerequisites/). On macOS, install Xcode Command Line Tools. On Windows, install the Microsoft C++ Build Tools and WebView2 Runtime.

## Prepare and launch

From the repository root:

```bash
uv sync --locked --group dev
cd frontend
npm ci
cd ../desktop
cargo install tauri-cli --version 2.13.1
cargo tauri dev
```

The Tauri CLI starts Vite from `frontend/` and opens the native Akepson window. The desktop shell then launches the project virtual-environment Python interpreter directly (not through a shell command), starts `myassistant serve` on a free loopback port, and waits for an authenticated settings response before connecting the React interface.

The API token is generated from operating-system randomness for this desktop process, passed to the backend through its environment, and returned to the frontend only through Tauri IPC. It stays in React memory; the desktop bootstrap does not write it to browser storage. The API only accepts the desktop webview origins `tauri://localhost` and `http://tauri.localhost`, plus the loopback Vite origin `http://127.0.0.1:5173` used by the desktop development server, when the launcher sets its private `MYASSISTANT_ALLOW_TAURI_ORIGIN=true` setting. Normal browser-launched API instances keep the stricter same-origin behavior.

On app exit, the Rust process manager sends a graceful shutdown signal, waits briefly, and force-stops the backend only if it does not exit. The backend inherits the user's existing environment and reads the ignored repository `.env` file from the project root; no secrets or user preferences are rewritten.

## Scope of this preview

The desktop runtime currently supports repository/developer builds only. A packaged release does not yet contain a standalone Python sidecar, installer assets, application signing, or update support; release bundling is deliberately disabled in the Tauri config until those pieces are ready. The development launcher reports a clear error if `.venv` has not been created with `uv sync`.

The desktop process chooses a free loopback port instead of claiming port 8000, and it verifies the backend using the freshly generated bearer token before accepting it as ready. It does not attach to or terminate an unrelated service that happens to be listening on the default API port.
