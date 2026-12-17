import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  ApiError,
  createMemory,
  deleteAllMemories,
  deleteLocalHistory,
  deleteMemory,
  exportMemories,
  getDiagnostics,
  getPersistenceSettings,
  listMemories,
  updateMemory,
  updatePersistenceMode,
} from "../api/client";
import { downloadJson } from "../utils/download";
import type {
  DiagnosticsReport,
  MemoryCategory,
  MemoryItem,
  PersistenceSettings,
} from "../api/client";

interface SettingsPanelProps {
  token: string;
  generationActive: boolean;
  onUnauthorized: () => void;
  onConversationsChanged: () => void;
  onHistoryPurged: () => void;
}

const categoryLabels: Record<MemoryCategory, string> = {
  preference: "Preference",
  personal_context: "Personal context",
  project: "Project",
  other: "Other",
};

function displayDate(value: string): string {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return "Unknown date";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function SettingsPanel({
  token,
  generationActive,
  onUnauthorized,
  onConversationsChanged,
  onHistoryPurged,
}: SettingsPanelProps) {
  const [settings, setSettings] = useState<PersistenceSettings | null>(null);
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [memoryDatabaseAvailable, setMemoryDatabaseAvailable] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isExportingDiagnostics, setIsExportingDiagnostics] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [memoryContent, setMemoryContent] = useState("");
  const [memoryCategory, setMemoryCategory] = useState<MemoryCategory>("preference");
  const [consentConfirmed, setConsentConfirmed] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);

  function handleError(caught: unknown): void {
    if (caught instanceof ApiError && caught.status === 401) {
      onUnauthorized();
      return;
    }
    setError(caught instanceof Error ? caught.message : "The request could not be completed.");
  }

  async function refreshSettings(): Promise<void> {
    setSettings(await getPersistenceSettings(token));
  }

  async function refreshMemories(): Promise<void> {
    const result = await listMemories(token);
    setMemories(result.memories);
    setMemoryDatabaseAvailable(result.database_available);
  }

  async function refreshAll(): Promise<void> {
    setIsLoading(true);
    setError(null);
    try {
      await Promise.all([refreshSettings(), refreshMemories()]);
    } catch (caught) {
      handleError(caught);
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void refreshAll();
  }, [token]);

  async function changePersistenceMode(): Promise<void> {
    if (!settings || isSaving || generationActive) return;
    const target = settings.persistence_mode === "local" ? "ephemeral" : "local";
    const explanation = target === "local"
      ? "Enable local history? Completed conversations will be stored in a SQLite file on this computer. The file is not encrypted by Akepson."
      : "Switch to ephemeral history? New conversations will stay in process memory. Existing SQLite history will remain on disk until you explicitly remove it.";
    if (!window.confirm(explanation)) return;

    setIsSaving(true);
    setError(null);
    setNotice(null);
    try {
      setSettings(await updatePersistenceMode(token, target));
      await onConversationsChanged();
      setNotice(target === "local"
        ? "Local history is enabled. Existing conversations remain available."
        : "Ephemeral mode is active. Any existing local database has been retained.");
    } catch (caught) {
      handleError(caught);
    } finally {
      setIsSaving(false);
    }
  }

  async function purgeLocalHistory(): Promise<void> {
    if (isSaving || generationActive) return;
    const confirmed = window.confirm(
      "Permanently remove every saved conversation and the local history database? This cannot be undone. The API will return to ephemeral mode.",
    );
    if (!confirmed) return;

    setIsSaving(true);
    setError(null);
    setNotice(null);
    try {
      const result = await deleteLocalHistory(token);
      setSettings(await getPersistenceSettings(token));
      onHistoryPurged();
      setNotice(
        "Removed " + result.conversations_deleted + " conversation(s). "
        + (result.database_file_removed
          ? "The local history database was removed."
          : "No local database file remained to remove."),
      );
    } catch (caught) {
      handleError(caught);
    } finally {
      setIsSaving(false);
    }
  }

  function resetMemoryForm(): void {
    setEditingId(null);
    setMemoryContent("");
    setMemoryCategory("preference");
    setConsentConfirmed(false);
  }

  function beginEdit(memory: MemoryItem): void {
    setEditingId(memory.id);
    setMemoryContent(memory.content);
    setMemoryCategory(memory.category);
    setConsentConfirmed(false);
  }

  async function saveMemory(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const content = memoryContent.trim();
    if (!content || !consentConfirmed || isSaving) return;

    setIsSaving(true);
    setError(null);
    setNotice(null);
    try {
      if (editingId) {
        await updateMemory(token, editingId, content, memoryCategory);
        setNotice("Memory updated after your confirmation.");
      } else {
        await createMemory(token, content, memoryCategory);
        setNotice("Memory saved after your confirmation.");
      }
      resetMemoryForm();
      await refreshMemories();
    } catch (caught) {
      handleError(caught);
    } finally {
      setIsSaving(false);
    }
  }

  async function removeMemory(memory: MemoryItem): Promise<void> {
    if (isSaving) return;
    if (!window.confirm("Delete this saved memory? It will no longer be supplied as context to future turns.")) return;
    setIsSaving(true);
    setError(null);
    setNotice(null);
    try {
      await deleteMemory(token, memory.id);
      if (editingId === memory.id) resetMemoryForm();
      await refreshMemories();
      setNotice("Memory deleted.");
    } catch (caught) {
      handleError(caught);
    } finally {
      setIsSaving(false);
    }
  }

  async function purgeMemories(): Promise<void> {
    if (isSaving) return;
    if (!window.confirm("Permanently delete all saved memories and remove the separate memory database? This does not delete conversation history.")) return;
    setIsSaving(true);
    setError(null);
    setNotice(null);
    try {
      const result = await deleteAllMemories(token);
      resetMemoryForm();
      await refreshMemories();
      setNotice(
        "Deleted " + result.memories_deleted + " memory item(s). "
        + (result.database_file_removed ? "The memory database was removed." : "No memory database file remained."),
      );
    } catch (caught) {
      handleError(caught);
    } finally {
      setIsSaving(false);
    }
  }

  async function downloadMemoryExport(): Promise<void> {
    if (isSaving) return;
    setIsSaving(true);
    setError(null);
    try {
      const blob = await exportMemories(token);
      downloadJson(blob, "akepson-memories.json");
    } catch (caught) {
      handleError(caught);
    } finally {
      setIsSaving(false);
    }
  }

  async function downloadDiagnosticsReport(): Promise<void> {
    if (isExportingDiagnostics) return;
    setIsExportingDiagnostics(true);
    setError(null);
    try {
      const report: DiagnosticsReport = await getDiagnostics(token);
      const blob = new Blob([JSON.stringify(report, null, 2) + "\\n"], {
        type: "application/json",
      });
      downloadJson(blob, "akepson-diagnostics.json");
      setNotice("A redacted technical report was exported. It does not contain chat or memory content.");
    } catch (caught) {
      handleError(caught);
    } finally {
      setIsExportingDiagnostics(false);
    }
  }

  return (
    <div className="settings-page">
      <section className="settings-intro">
        <p className="eyebrow">PRIVACY CONTROLS</p>
        <h2>Data stays under your control</h2>
        <p>Choose what Akepson keeps, inspect the memories you approved, and remove local data when you decide.</p>
      </section>

      {error && <p className="settings-message settings-error" role="alert">{error}</p>}
      {notice && <p className="settings-message settings-notice" role="status">{notice}</p>}

      <section className="settings-card" aria-labelledby="diagnostics-heading">
        <div className="settings-card-heading">
          <div>
            <p className="eyebrow">SUPPORT</p>
            <h3 id="diagnostics-heading">Redacted diagnostics</h3>
          </div>
          <button
            className="secondary-button"
            type="button"
            onClick={() => void downloadDiagnosticsReport()}
            disabled={isExportingDiagnostics}
          >
            {isExportingDiagnostics ? "Preparing report…" : "Export diagnostics"}
          </button>
        </div>
        <p className="settings-description">
          Create a report on demand with the Akepson version, operating-system family, Python version,
          storage mode, default model, and local model-provider availability.
        </p>
        <p className="settings-muted">
          The report excludes conversations, approved memories, bearer tokens, server addresses,
          local file paths, and environment-variable values. It is generated only when you request it.
          It does not yet include startup logs or stack traces.
        </p>
      </section>

      <section className="settings-card" aria-labelledby="history-heading">
        <div className="settings-card-heading">
          <div>
            <p className="eyebrow">CONVERSATION STORAGE</p>
            <h3 id="history-heading">Local history</h3>
          </div>
          {settings && (
            <span className="settings-mode-label">
              {settings.persistence_mode === "local" ? "Local storage on" : "Ephemeral"}
            </span>
          )}
        </div>
        {isLoading ? (
          <p className="settings-muted">Loading privacy settings…</p>
        ) : settings ? (
          <>
            <p className="settings-description">
              {settings.persistence_mode === "local"
                ? "Completed conversations are saved in a local SQLite database and can be restored after the API restarts."
                : "Conversations are held in API process memory and disappear when the API stops. No conversation database is written in ephemeral mode."}
            </p>
            <p className="settings-muted">
              Setting source: {settings.configuration_source}. Changes apply immediately; restart required: no.
            </p>
            {settings.persistence_mode === "local" && (
              <p className="settings-warning">
                The SQLite file is not encrypted by Akepson. Use operating-system disk encryption and protect access to your account.
              </p>
            )}
            <div className="settings-actions">
              <button
                className="secondary-button"
                type="button"
                onClick={() => void changePersistenceMode()}
                disabled={isSaving || generationActive}
              >
                {settings.persistence_mode === "local" ? "Switch to ephemeral" : "Enable local history"}
              </button>
              {(settings.persistence_mode === "local" || settings.local_history_available) && (
                <button
                  className="danger-button"
                  type="button"
                  onClick={() => void purgeLocalHistory()}
                  disabled={isSaving || generationActive}
                >
                  Delete all local history
                </button>
              )}
            </div>
            {generationActive && <p className="settings-muted">Stop the active generation before changing or deleting history.</p>}
          </>
        ) : (
          <p className="settings-muted">Privacy settings could not be loaded.</p>
        )}
      </section>

      <section className="settings-card" aria-labelledby="memory-heading">
        <div className="settings-card-heading">
          <div>
            <p className="eyebrow">USER-APPROVED CONTEXT</p>
            <h3 id="memory-heading">Long-term memories <span>{memories.length}</span></h3>
          </div>
          <div className="settings-actions">
            <button className="secondary-button" type="button" onClick={() => void downloadMemoryExport()} disabled={isSaving}>
              Export JSON
            </button>
            {(memoryDatabaseAvailable || memories.length > 0) && (
              <button className="danger-button" type="button" onClick={() => void purgeMemories()} disabled={isSaving}>
                Delete all
              </button>
            )}
          </div>
        </div>
        <p className="settings-description">
          Memories are separate from chat transcripts. Akepson never creates them automatically; each item below was explicitly approved.
        </p>

        {isLoading ? (
          <p className="settings-muted">Loading approved memories…</p>
        ) : memories.length === 0 ? (
          <p className="settings-empty">No saved memories. Add only information you want the assistant to use as reference context.</p>
        ) : (
          <ul className="memory-list">
            {memories.map((memory) => (
              <li className="memory-item" key={memory.id}>
                <div className="memory-item-content">
                  <div className="memory-item-meta">
                    <span>{categoryLabels[memory.category]}</span>
                    <span>Approved {displayDate(memory.consented_at)}</span>
                  </div>
                  <p>{memory.content}</p>
                  <span className="memory-provenance">Provenance: {memory.provenance}</span>
                </div>
                <div className="memory-item-actions">
                  <button className="secondary-button" type="button" onClick={() => beginEdit(memory)} disabled={isSaving}>
                    Edit
                  </button>
                  <button className="danger-button" type="button" onClick={() => void removeMemory(memory)} disabled={isSaving}>
                    Delete
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}

        <form className="memory-form" onSubmit={(event) => void saveMemory(event)}>
          <div className="memory-form-heading">
            <h4>{editingId ? "Edit approved memory" : "Add a memory"}</h4>
            {editingId && <button className="text-button" type="button" onClick={resetMemoryForm}>Cancel edit</button>}
          </div>
          <label htmlFor="memory-content">Memory content</label>
          <textarea
            id="memory-content"
            value={memoryContent}
            maxLength={2000}
            rows={3}
            onChange={(event) => setMemoryContent(event.target.value)}
            placeholder="For example: I prefer concise project summaries."
            disabled={isSaving}
            required
          />
          <label htmlFor="memory-category">Category</label>
          <select
            id="memory-category"
            value={memoryCategory}
            onChange={(event) => setMemoryCategory(event.target.value as MemoryCategory)}
            disabled={isSaving}
          >
            {Object.entries(categoryLabels).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
          <label className="consent-check">
            <input
              type="checkbox"
              checked={consentConfirmed}
              onChange={(event) => setConsentConfirmed(event.target.checked)}
              disabled={isSaving}
              required
            />
            I confirm that I want to save this information as long-term memory.
          </label>
          <p className="settings-warning">
            Do not save passwords, API keys, financial credentials, or highly sensitive personal information.
          </p>
          <div className="settings-actions">
            <button className="primary-button" type="submit" disabled={isSaving || !memoryContent.trim() || !consentConfirmed}>
              {isSaving ? "Saving…" : editingId ? "Confirm memory update" : "Save approved memory"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
