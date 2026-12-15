export function WorkspaceHeader() {
  return (
    <header className="workspace-header">
      <div>
        <p className="eyebrow">LOCAL WORKSPACE</p>
        <h1>Conversations</h1>
      </div>
      <div className="connection-status" role="status" aria-live="polite">
        <span className="status-dot" aria-hidden="true" />
        <span>API integration next</span>
      </div>
    </header>
  );
}
