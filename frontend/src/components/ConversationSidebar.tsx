import type { ConversationSummary } from "../api/client";

interface ConversationSidebarProps {
  conversations: ConversationSummary[];
  selectedId: string | null;
  busy: boolean;
  onNew: () => void;
  onOpen: (conversationId: string) => void;
  onRename: (conversation: ConversationSummary) => void;
  onExport: (conversation: ConversationSummary) => void;
  onExportAll: () => void;
  onDelete: (conversation: ConversationSummary) => void;
}

function formatDate(value: string): string {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return "";
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export function ConversationSidebar({
  conversations,
  selectedId,
  busy,
  onNew,
  onOpen,
  onRename,
  onExport,
  onExportAll,
  onDelete,
}: ConversationSidebarProps) {
  return (
    <aside className="conversation-sidebar" aria-label="Conversations">
      <div className="conversation-sidebar-heading">
        <div>
          <p className="eyebrow">YOUR SPACE</p>
          <h2>Conversations <span>{conversations.length}</span></h2>
        </div>
        <div className="conversation-sidebar-heading-actions">
          <button className="new-conversation-button" type="button" onClick={onNew} disabled={busy}>
            New
          </button>
          <button
            className="export-all-button"
            type="button"
            onClick={onExportAll}
            disabled={busy || conversations.length === 0}
            title="Export all conversations"
          >
            Export
          </button>
        </div>
      </div>
      {conversations.length === 0 ? (
        <p className="conversation-list-empty">
          Your conversations will appear here after you send your first message.
        </p>
      ) : (
        <ul className="conversation-list">
          {conversations.map((conversation) => (
            <li className="conversation-list-row" key={conversation.id}>
              <button
                className={selectedId === conversation.id ? "conversation-list-item selected" : "conversation-list-item"}
                type="button"
                onClick={() => onOpen(conversation.id)}
                disabled={busy}
                aria-current={selectedId === conversation.id ? "page" : undefined}
              >
                <span className="conversation-list-title">{conversation.title}</span>
                <span className="conversation-list-meta">
                  {conversation.model} · {formatDate(conversation.updated_at)}
                </span>
              </button>
              <div className="conversation-list-actions">
                <button
                  className="conversation-action-button"
                  type="button"
                  aria-label={"Rename " + conversation.title}
                  title="Rename conversation"
                  onClick={() => onRename(conversation)}
                  disabled={busy}
                >
                  ✎
                </button>
                <button
                  className="conversation-action-button"
                  type="button"
                  aria-label={"Export " + conversation.title}
                  title="Export conversation"
                  onClick={() => onExport(conversation)}
                  disabled={busy}
                >
                  ↓
                </button>
                <button
                  className="conversation-delete-button"
                  type="button"
                  aria-label={"Delete " + conversation.title}
                  title="Delete conversation"
                  onClick={() => onDelete(conversation)}
                  disabled={busy}
                >
                  ×
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      <p className="conversation-sidebar-note">
        The list reflects conversations currently available from the local API.
      </p>
    </aside>
  );
}
