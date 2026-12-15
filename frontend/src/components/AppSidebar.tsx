const navigationItems = [
  { label: "Workspace", active: true },
  { label: "Conversations", active: false },
  { label: "Memories", active: false },
  { label: "Settings", active: false },
];

export function AppSidebar() {
  return (
    <aside className="sidebar" aria-label="Main navigation">
      <a className="brand" href="#workspace" aria-label="Akepson home">
        <span className="brand-mark" aria-hidden="true">A</span>
        <span className="brand-copy">
          <strong>Akepson</strong>
          <span>Personal workspace</span>
        </span>
      </a>
      <div className="sidebar-section-label">Workspace</div>
      <nav>
        <ul className="navigation-list">
          {navigationItems.map((item) => (
            <li key={item.label}>
              <span
                className={item.active ? "navigation-item active" : "navigation-item"}
                aria-current={item.active ? "page" : undefined}
                aria-disabled={!item.active}
              >
                <span className="navigation-marker" aria-hidden="true" />
                {item.label}
                {!item.active && <span className="coming-soon">Soon</span>}
              </span>
            </li>
          ))}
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
