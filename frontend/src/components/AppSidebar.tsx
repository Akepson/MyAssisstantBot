interface AppSidebarProps {
  activeView: "workspace" | "settings";
  authenticated: boolean;
  onNavigate: (view: "workspace" | "settings") => void;
}

export function AppSidebar({ activeView, authenticated, onNavigate }: AppSidebarProps) {
  return (
    <aside className="sidebar" aria-label="Main navigation">
      <a className="brand" href="#workspace" aria-label="Akepson home" onClick={() => onNavigate("workspace")}>
        <span className="brand-mark" aria-hidden="true">A</span>
        <span className="brand-copy">
          <strong>Akepson</strong>
          <span>Personal workspace</span>
        </span>
      </a>
      <div className="sidebar-section-label">Workspace</div>
      <nav>
        <ul className="navigation-list">
          <li>
            <button
              className={activeView === "workspace" ? "navigation-item active" : "navigation-item"}
              type="button"
              onClick={() => onNavigate("workspace")}
              aria-current={activeView === "workspace" ? "page" : undefined}
            >
              <span className="navigation-marker" aria-hidden="true" />
              Workspace
            </button>
          </li>
          <li>
            <button
              className={activeView === "settings" ? "navigation-item active" : "navigation-item"}
              type="button"
              onClick={() => onNavigate("settings")}
              disabled={!authenticated}
              aria-current={activeView === "settings" ? "page" : undefined}
            >
              <span className="navigation-marker" aria-hidden="true" />
              Privacy & memory
            </button>
          </li>
        </ul>
      </nav>
      <div className="sidebar-bottom">
        <span className="privacy-indicator" aria-hidden="true" />
        <div>
          <strong>Private by default</strong>
          <span>Conversations stay local</span>
        </div>
      </div>
    </aside>
  );
}
