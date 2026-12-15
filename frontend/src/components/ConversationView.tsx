import type { FormEvent } from "react";

import type { AvailableModel, ConversationMessage } from "../api/client";

interface ConversationViewProps {
  messages: ConversationMessage[];
  models: AvailableModel[];
  selectedModel: string;
  draft: string;
  busy: boolean;
  status: string | null;
  error: string | null;
  conversationTitle: string | null;
  conversationModel: string | null;
  hasConversation: boolean;
  onModelChange: (model: string) => void;
  onDraftChange: (draft: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onCancel: () => void;
}

export function ConversationView({
  messages,
  models,
  selectedModel,
  draft,
  busy,
  status,
  error,
  conversationTitle,
  conversationModel,
  hasConversation,
  onModelChange,
  onDraftChange,
  onSubmit,
  onCancel,
}: ConversationViewProps) {
  return (
    <section className="conversation-view" aria-label="Chat">
      <header className="conversation-view-header">
        <div>
          <p className="eyebrow">CURRENT CONVERSATION</p>
          <h2>{conversationTitle ?? "New conversation"}</h2>
        </div>
        {hasConversation ? (
          <div className="conversation-model-locked">
            <span>Conversation model</span>
            <strong>{conversationModel ?? "Loading…"}</strong>
          </div>
        ) : (
          <label className="model-picker">
            <span>Model for new conversation</span>
            <select
              value={selectedModel}
              onChange={(event) => onModelChange(event.currentTarget.value)}
              disabled={busy || models.length === 0}
              aria-label="Select model"
            >
              {models.map((model) => (
                <option value={model.name} key={model.name}>{model.name}</option>
              ))}
            </select>
          </label>
        )}
      </header>

      <div className="message-list" aria-live="polite" aria-relevant="additions text">
        {messages.length === 0 ? (
          <div className="chat-empty-state">
            <div className="welcome-mark" aria-hidden="true"><span /><span /><span /></div>
            <h3>What would you like to work on?</h3>
            <p>Your messages are sent to the local model through Akepson&apos;s API.</p>
          </div>
        ) : (
          messages.map((message, index) => (
            <article
              className={`chat-message chat-message-${message.role}`}
              key={`${index}-${message.role}`}
            >
              <span className="chat-message-role">{message.role === "user" ? "You" : "Akepson"}</span>
              <p>{message.content}</p>
            </article>
          ))
        )}
        {status && <p className="stream-status" role="status">{status}</p>}
        {error && <p className="stream-error" role="alert">{error}</p>}
      </div>

      <form className="message-composer" onSubmit={onSubmit}>
        <label htmlFor="message-draft">Message</label>
        <textarea
          id="message-draft"
          value={draft}
          onChange={(event) => onDraftChange(event.currentTarget.value)}
          placeholder="Message Akepson…"
          rows={3}
          maxLength={32_000}
          disabled={busy || models.length === 0}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              event.currentTarget.form?.requestSubmit();
            }
          }}
        />
        <div className="composer-footer">
          <span>Enter to send · Shift + Enter for a new line</span>
          {busy ? (
            <button className="stop-generation-button" type="button" onClick={onCancel}>
              Stop generating
            </button>
          ) : (
            <button
              className="send-message-button"
              type="submit"
              disabled={!draft.trim() || models.length === 0}
            >
              Send message
            </button>
          )}
        </div>
      </form>
    </section>
  );
}
