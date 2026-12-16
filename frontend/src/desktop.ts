export interface DesktopConnection {
  api_base_url: string;
  api_token: string;
}

interface TauriCore {
  invoke<T>(command: string): Promise<T>;
}

declare global {
  interface Window {
    __TAURI__?: {
      core?: TauriCore;
    };
  }
}

export function isDesktopRuntime(): boolean {
  return typeof window !== "undefined" && typeof window.__TAURI__?.core?.invoke === "function";
}

export function startDesktopBackend(): Promise<DesktopConnection> {
  const invoke = window.__TAURI__?.core?.invoke;
  if (!invoke) {
    return Promise.reject(new Error("The native desktop bridge is unavailable."));
  }
  return invoke<DesktopConnection>("start_backend");
}
