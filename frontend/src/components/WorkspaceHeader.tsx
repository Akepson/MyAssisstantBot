interface WorkspaceHeaderProps {
  title?: string;
  connectionLabel: string;
  connectionTone: "online" | "checking" | "offline";
  apiVersion: string | null;
  isChecking: boolean;
  onCheck: () => void;
}

export function WorkspaceHeader({
  title = "Workspace",
  connectionLabel,
  connectionTone,
  apiVersion,
  isChecking,
  onCheck,
}: WorkspaceHeaderProps) {
  return (
    <header className="workspace-header">
      <div>
        <p className="eyebrow">LOCAL WORKSPACE</p>
        <h1>{title}</h1>
      </div>
      <div className="header-actions">
        {apiVersion && <span className="api-version">API v{apiVersion}</span>}
        <div className={`connection-status ${connectionTone}`} role="status" aria-live="polite">
          <span className="status-dot" aria-hidden="true" />
          <span>{connectionLabel}</span>
        </div>
        <button
          className="check-status-button"
          type="button"
          onClick={onCheck}
          disabled={isChecking}
        >
          {isChecking ? "Checking…" : "Check"}
        </button>
      </div>
    </header>
  );
}
