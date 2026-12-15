import { AppSidebar } from "./components/AppSidebar";
import { EmptyWorkspace } from "./components/EmptyWorkspace";
import { WorkspaceHeader } from "./components/WorkspaceHeader";

export function App() {
  return (
    <div className="app-shell">
      <AppSidebar />
      <main className="workspace" id="conversations">
        <WorkspaceHeader />
        <EmptyWorkspace />
        <footer className="workspace-footer">
          <span>Akepson runs on your machine.</span>
          <span>Local-first by design</span>
        </footer>
      </main>
    </div>
  );
}
