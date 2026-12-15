import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";

import { ApiError, getHealth, listModels } from "./api/client";
import type { AvailableModel } from "./api/client";
import { AppSidebar } from "./components/AppSidebar";
import { ConnectionPanel } from "./components/ConnectionPanel";
import { EmptyWorkspace } from "./components/EmptyWorkspace";
import { ModelCatalogue } from "./components/ModelCatalogue";
import { WorkspaceHeader } from "./components/WorkspaceHeader";

type ApiStatus = "checking" | "available" | "unavailable";

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "The request could not be completed.";
}

export function App() {
  const [apiStatus, setApiStatus] = useState<ApiStatus>("checking");
  const [apiVersion, setApiVersion] = useState<string | null>(null);
  const [tokenDraft, setTokenDraft] = useState("");
  const [apiToken, setApiToken] = useState<string | null>(null);
  const [models, setModels] = useState<AvailableModel[]>([]);
  const [isConnecting, setIsConnecting] = useState(false);
  const [isRefreshingModels, setIsRefreshingModels] = useState(false);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [modelError, setModelError] = useState<string | null>(null);

  const checkApi = useCallback(async (signal?: AbortSignal): Promise<void> => {
    setApiStatus("checking");
    try {
      const health = await getHealth(signal);
      setApiVersion(health.version);
      setApiStatus("available");
    } catch {
      if (signal?.aborted) return;
      setApiVersion(null);
      setApiStatus("unavailable");
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void checkApi(controller.signal);
    return () => controller.abort();
  }, [checkApi]);

  async function connect(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const candidate = tokenDraft.trim();
    if (!candidate || apiStatus !== "available") return;

    setIsConnecting(true);
    setConnectionError(null);
    setModelError(null);
    try {
      const availableModels = await listModels(candidate);
      setApiToken(candidate);
      setModels(availableModels);
      setTokenDraft("");
    } catch (error) {
      if (error instanceof ApiError && error.status !== 401) {
        setApiToken(candidate);
        setModels([]);
        setTokenDraft("");
        setModelError(error.message);
      } else {
        setConnectionError(errorMessage(error));
      }
    } finally {
      setIsConnecting(false);
    }
  }

  async function refreshModels(): Promise<void> {
    if (!apiToken || isRefreshingModels) return;
    setIsRefreshingModels(true);
    setModelError(null);
    try {
      setModels(await listModels(apiToken));
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        forgetToken();
        setConnectionError("The local API token was rejected. Enter the current token shown by the server.");
      } else {
        setModelError(errorMessage(error));
      }
    } finally {
      setIsRefreshingModels(false);
    }
  }

  function forgetToken(): void {
    setApiToken(null);
    setModels([]);
    setModelError(null);
    setConnectionError(null);
    setTokenDraft("");
  }

  const connectionLabel = apiToken
    ? "Authenticated"
    : apiStatus === "available"
      ? "API available"
      : apiStatus === "checking"
        ? "Checking local API"
        : "API unavailable";
  const connectionTone = apiToken || apiStatus === "available"
    ? "online"
    : apiStatus === "checking"
      ? "checking"
      : "offline";

  return (
    <div className="app-shell">
      <AppSidebar />
      <main className="workspace" id="workspace">
        <WorkspaceHeader
          connectionLabel={connectionLabel}
          connectionTone={connectionTone}
          apiVersion={apiVersion}
          isChecking={apiStatus === "checking"}
          onCheck={() => void checkApi()}
        />
        <div className="workspace-content">
          {!apiToken ? (
            <ConnectionPanel
              apiStatus={apiStatus}
              token={tokenDraft}
              isConnecting={isConnecting}
              error={connectionError}
              onTokenChange={setTokenDraft}
              onSubmit={(event) => void connect(event)}
              onCheckApi={() => void checkApi()}
            />
          ) : (
            <>
              <section className="connected-panel" aria-label="Local API connection">
                <div>
                  <span className="connected-indicator" aria-hidden="true" />
                  <div>
                    <strong>Connected to your local API</strong>
                    <p>The bearer token is held in memory and is not saved by this page.</p>
                  </div>
                </div>
                <button className="secondary-button" type="button" onClick={forgetToken}>
                  Forget token
                </button>
              </section>
              <ModelCatalogue
                models={models}
                isLoading={isRefreshingModels}
                error={modelError}
                onRefresh={() => void refreshModels()}
              />
              <EmptyWorkspace />
            </>
          )}
        </div>
        <footer className="workspace-footer">
          <span>Akepson runs on your machine.</span>
          <span>Local-first by design</span>
        </footer>
      </main>
    </div>
  );
}
