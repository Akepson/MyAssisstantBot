import type { FormEvent } from "react";

type ApiStatus = "checking" | "available" | "unavailable";

interface ConnectionPanelProps {
  apiStatus: ApiStatus;
  token: string;
  isConnecting: boolean;
  error: string | null;
  onTokenChange: (value: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onCheckApi: () => void;
}

export function ConnectionPanel({
  apiStatus,
  token,
  isConnecting,
  error,
  onTokenChange,
  onSubmit,
  onCheckApi,
}: ConnectionPanelProps) {
  const apiAvailable = apiStatus === "available";
  return (
    <section className="connection-card" aria-labelledby="connection-title">
      <div className="connection-card-heading">
        <span className="eyebrow">LOCAL CONNECTION</span>
        <h2 id="connection-title">Connect to Akepson</h2>
        <p>
          Enter the temporary bearer token printed in the terminal where the local
          API is running. The token stays in this page&apos;s memory.
        </p>
      </div>
      <form className="connection-form" onSubmit={onSubmit}>
        <label htmlFor="api-token">Local API token</label>
        <input
          id="api-token"
          type="password"
          value={token}
          onChange={(event) => onTokenChange(event.currentTarget.value)}
          autoComplete="off"
          spellCheck={false}
          placeholder="Paste the token from the server terminal"
          disabled={!apiAvailable || isConnecting}
          required
        />
        <button type="submit" disabled={!apiAvailable || !token.trim() || isConnecting}>
          {isConnecting ? "Connecting…" : "Connect"}
        </button>
      </form>
      {error && <p className="connection-error" role="alert">{error}</p>}
      {!apiAvailable && (
        <div className="connection-help">
          <p>
            {apiStatus === "checking"
              ? "Checking whether the local API is responding…"
              : "The local API is not reachable yet. Start it from the repository root:"}
          </p>
          {apiStatus === "unavailable" && <code>uv run myassistant serve</code>}
          <button className="text-button" type="button" onClick={onCheckApi}>
            Check again
          </button>
        </div>
      )}
    </section>
  );
}
