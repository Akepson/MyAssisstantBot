import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

import {
  ApiError,
  configureApiBaseUrl,
  createConversation,
  deleteConversation,
  exportAllConversations,
  exportConversation,
  getConversation,
  getHealth,
  listConversations,
  listModels,
  renameConversation,
  streamMessage,
} from "./api/client";
import type {
  AvailableModel,
  ConversationMessage,
  ConversationSummary,
} from "./api/client";
import type { AssistantStreamEvent } from "./api/sse";
import { AppSidebar } from "./components/AppSidebar";
import { ConnectionPanel } from "./components/ConnectionPanel";
import { ConversationSidebar } from "./components/ConversationSidebar";
import { ConversationView } from "./components/ConversationView";
import { ModelCatalogue } from "./components/ModelCatalogue";
import { SettingsPanel } from "./components/SettingsPanel";
import { downloadJson } from "./utils/download";
import { WorkspaceHeader } from "./components/WorkspaceHeader";
import { isDesktopRuntime, startDesktopBackend } from "./desktop";

type ApiStatus = "checking" | "available" | "unavailable";
type WorkspaceView = "workspace" | "settings";

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "The request could not be completed.";
}

function updateLastAssistant(
  messages: ConversationMessage[],
  content: string,
): ConversationMessage[] {
  const next = [...messages];
  const last = next[next.length - 1];
  if (last?.role === "assistant") {
    next[next.length - 1] = { ...last, content };
  }
  return next;
}

export function App() {
  const desktopRuntime = isDesktopRuntime();
  const [desktopStartupState, setDesktopStartupState] = useState<"starting" | "ready" | "failed">(
    desktopRuntime ? "starting" : "ready",
  );
  const [desktopStartupError, setDesktopStartupError] = useState<string | null>(null);
  const [apiStatus, setApiStatus] = useState<ApiStatus>("checking");
  const [activeView, setActiveView] = useState<WorkspaceView>("workspace");
  const [apiVersion, setApiVersion] = useState<string | null>(null);
  const [tokenDraft, setTokenDraft] = useState("");
  const [apiToken, setApiToken] = useState<string | null>(null);
  const [models, setModels] = useState<AvailableModel[]>([]);
  const [selectedModel, setSelectedModel] = useState("");
  const [isConnecting, setIsConnecting] = useState(false);
  const [isRefreshingModels, setIsRefreshingModels] = useState(false);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [modelError, setModelError] = useState<string | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [currentConversationId, setCurrentConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [isOpeningConversation, setIsOpeningConversation] = useState(false);
  const [conversationModel, setConversationModel] = useState<string | null>(null);
  const [streamStatus, setStreamStatus] = useState<string | null>(null);
  const [streamError, setStreamError] = useState<string | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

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

  const startDesktop = useCallback(async (): Promise<void> => {
    if (!isDesktopRuntime()) return;
    setDesktopStartupState("starting");
    setDesktopStartupError(null);
    setApiStatus("checking");
    try {
      const connection = await startDesktopBackend();
      configureApiBaseUrl(connection.api_base_url);
      const health = await getHealth();
      let discoveredModels: AvailableModel[] = [];
      let catalogueError: string | null = null;
      try {
        discoveredModels = await listModels(connection.api_token);
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) throw error;
        catalogueError = errorMessage(error);
      }
      const availableConversations = await listConversations(connection.api_token);
      setApiToken(connection.api_token);
      setApiVersion(health.version);
      setApiStatus("available");
      setModels(discoveredModels);
      setConversations(availableConversations);
      setModelError(catalogueError);
      setDesktopStartupState("ready");
    } catch (error) {
      setApiStatus("unavailable");
      setDesktopStartupError(errorMessage(error));
      setDesktopStartupState("failed");
    }
  }, []);

  useEffect(() => {
    if (desktopRuntime) {
      void startDesktop();
      return;
    }
    const controller = new AbortController();
    void checkApi(controller.signal);
    return () => controller.abort();
  }, [checkApi, desktopRuntime, startDesktop]);

  useEffect(() => {
    if (models.length === 0) {
      setSelectedModel("");
      return;
    }
    if (!models.some((model) => model.name === selectedModel)) {
      setSelectedModel(models[0]?.name ?? "");
    }
  }, [models, selectedModel]);

  const refreshConversations = useCallback(async (token: string): Promise<void> => {
    const result = await listConversations(token);
    setConversations(result);
  }, []);

  function forgetToken(): void {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    setApiToken(null);
    setActiveView("workspace");
    setModels([]);
    setSelectedModel("");
    setModelError(null);
    setConnectionError(null);
    setConversations([]);
    setCurrentConversationId(null);
    setConversationModel(null);
    setMessages([]);
    setDraft("");
    setStreamStatus(null);
    setStreamError(null);
    setIsSending(false);
    setIsOpeningConversation(false);
  }

  async function connect(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const candidate = tokenDraft.trim();
    if (!candidate || apiStatus !== "available") return;

    setIsConnecting(true);
    setConnectionError(null);
    setModelError(null);
    try {
      let discoveredModels: AvailableModel[] = [];
      let catalogueError: string | null = null;
      try {
        discoveredModels = await listModels(candidate);
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) throw error;
        catalogueError = errorMessage(error);
      }

      const availableConversations = await listConversations(candidate);
      setApiToken(candidate);
      setModels(discoveredModels);
      setConversations(availableConversations);
      setModelError(catalogueError);
      setTokenDraft("");
    } catch (error) {
      setConnectionError(errorMessage(error));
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

  async function openConversation(conversationId: string): Promise<void> {
    if (!apiToken || isSending || isOpeningConversation || conversationId === currentConversationId) return;
    setIsOpeningConversation(true);
    setStreamError(null);
    setStreamStatus(null);
    try {
      const detail = await getConversation(apiToken, conversationId);
      setCurrentConversationId(detail.id);
      setConversationModel(detail.model);
      setMessages(detail.messages);
      setDraft("");
      const modelIsInstalled = models.some((model) => model.name === detail.model);
      if (!modelIsInstalled) {
        setModelError(`The conversation uses ${detail.model}, which is not currently listed as installed.`);
      }
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        forgetToken();
        setConnectionError("The local API token was rejected. Enter the current token shown by the server.");
      } else {
        setStreamError(errorMessage(error));
      }
    } finally {
      setIsOpeningConversation(false);
    }
  }

  function startNewConversation(): void {
    if (isSending || isOpeningConversation) return;
    setCurrentConversationId(null);
    setConversationModel(null);
    setMessages([]);
    setDraft("");
    setStreamStatus(null);
    setStreamError(null);
    setModelError(null);
  }

  async function removeConversation(conversation: ConversationSummary): Promise<void> {
    if (!apiToken || isSending) return;
    const confirmed = window.confirm(`Delete “${conversation.title}” and its available conversation history?`);
    if (!confirmed) return;
    try {
      await deleteConversation(apiToken, conversation.id);
      setConversations((current) => current.filter((item) => item.id !== conversation.id));
      if (currentConversationId === conversation.id) startNewConversation();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        forgetToken();
        setConnectionError("The local API token was rejected. Enter the current token shown by the server.");
      } else {
        setStreamError(errorMessage(error));
      }
    }
  }

  async function renameConversationTitle(conversation: ConversationSummary): Promise<void> {
    if (!apiToken || isSending) return;
    const proposed = window.prompt("Rename conversation (up to 80 characters):", conversation.title);
    if (proposed === null) return;
    const title = proposed.trim();
    if (!title) {
      setStreamError("A conversation title cannot be empty.");
      return;
    }
    try {
      const updated = await renameConversation(apiToken, conversation.id, title);
      setConversations((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        forgetToken();
        setConnectionError("The local API token was rejected. Enter the current token shown by the server.");
      } else {
        setStreamError(errorMessage(error));
      }
    }
  }

  async function exportOneConversation(conversation: ConversationSummary): Promise<void> {
    if (!apiToken) return;
    try {
      const blob = await exportConversation(apiToken, conversation.id);
      downloadJson(blob, "akepson-conversation-" + conversation.id + ".json");
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        forgetToken();
        setConnectionError("The local API token was rejected. Enter the current token shown by the server.");
      } else {
        setStreamError(errorMessage(error));
      }
    }
  }

  async function exportAllChatHistory(): Promise<void> {
    if (!apiToken || conversations.length === 0) return;
    try {
      const blob = await exportAllConversations(apiToken);
      downloadJson(blob, "akepson-conversations.json");
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        forgetToken();
        setConnectionError("The local API token was rejected. Enter the current token shown by the server.");
      } else {
        setStreamError(errorMessage(error));
      }
    }
  }

  function handleSettingsUnauthorized(): void {
    forgetToken();
    setConnectionError("The local API token was rejected. Enter the current token shown by the server.");
  }

  async function refreshConversationListFromSettings(): Promise<void> {
    if (!apiToken) return;
    await refreshConversations(apiToken);
  }

  function handleLocalHistoryPurged(): void {
    setConversations([]);
    setCurrentConversationId(null);
    setConversationModel(null);
    setMessages([]);
    setDraft("");
    setStreamStatus(null);
    setStreamError(null);
  }

  function cancelGeneration(): void {
    abortControllerRef.current?.abort();
  }

  async function sendMessage(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    if (!apiToken || !draft.trim() || !selectedModel || isSending || isOpeningConversation) return;

    const content = draft.trim();
    setDraft("");
    setIsSending(true);
    setStreamStatus("Preparing your message…");
    setStreamError(null);

    const controller = new AbortController();
    abortControllerRef.current = controller;
    let conversationId = currentConversationId;
    let assistantContent = "";
    let receivedTerminal = false;
    let receivedFailure = false;
    let receivedRetryableFailure = false;
    let messageAdded = false;

    try {
      if (!conversationId) {
        const created = await createConversation(apiToken, selectedModel);
        conversationId = created.id;
        setCurrentConversationId(created.id);
        setConversationModel(created.model);
      }

      setMessages((current) => [
        ...current,
        { role: "user", content },
        { role: "assistant", content: "Thinking…" },
      ]);
      messageAdded = true;
      setStreamStatus("Waiting for the local model…");

      await streamMessage(apiToken, conversationId, content, controller.signal, (streamEvent: AssistantStreamEvent) => {
        switch (streamEvent.type) {
          case "started":
            setStreamStatus(streamEvent.model
              ? `Generating with ${streamEvent.model}…`
              : "Generating response…");
            break;
          case "retrying":
            setStreamStatus(
              `Temporary provider issue. Retry ${streamEvent.attempt}/${streamEvent.maxAttempts} in ${streamEvent.delaySeconds.toFixed(1)}s…`,
            );
            break;
          case "delta":
            assistantContent += streamEvent.content;
            setMessages((current) => updateLastAssistant(current, assistantContent));
            setStreamStatus(null);
            break;
          case "completed":
            receivedTerminal = true;
            setMessages((current) => updateLastAssistant(
              current,
              streamEvent.content || assistantContent,
            ));
            setStreamStatus(null);
            break;
          case "failed":
            receivedTerminal = true;
            receivedFailure = true;
            receivedRetryableFailure = streamEvent.retryable;
            setMessages((current) => updateLastAssistant(current, streamEvent.message));
            setStreamStatus(null);
            if (streamEvent.retryable) {
              setDraft(content);
              setStreamError("This request can be retried. Review the message and send it again when ready.");
            }
            break;
        }
      });

      if (!receivedTerminal) {
        setMessages((current) => updateLastAssistant(
          current,
          "The connection ended before the reply completed.",
        ));
        setStreamError("Your original message has been restored to the composer. Review it and submit it manually; Akepson will not replay a possibly accepted request automatically.");
        setDraft(content);
      } else if (receivedFailure && !receivedRetryableFailure) {
        setStreamError("The model could not complete this request. You can continue with a new message.");
      }
    } catch (error) {
      const wasAborted = error instanceof DOMException && error.name === "AbortError";
      if (messageAdded) {
        setMessages((current) => updateLastAssistant(
          current,
          wasAborted ? "Generation stopped." : errorMessage(error),
        ));
      }
      setStreamStatus(null);
      if (wasAborted) {
        // Cancellation is explicit; never replay the request automatically.
      } else {
        setDraft(content);
        if (error instanceof ApiError && error.status === 401) {
          forgetToken();
          setConnectionError("The local API token was rejected. Enter the current token shown by the server.");
        } else {
          setStreamError(messageAdded
            ? "The message remains in this conversation. The draft has been restored so you can deliberately retry."
            : errorMessage(error));
        }
      }
    } finally {
      abortControllerRef.current = null;
      setIsSending(false);
      if (apiToken) {
        try {
          await refreshConversations(apiToken);
        } catch (error) {
          if (error instanceof ApiError && error.status === 401) {
            forgetToken();
            setConnectionError("The local API token was rejected. Enter the current token shown by the server.");
          }
        }
      }
    }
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
  const currentConversation = conversations.find((item) => item.id === currentConversationId) ?? null;

  return (
    <div className="app-shell">
      <AppSidebar
        activeView={activeView}
        authenticated={apiToken !== null}
        onNavigate={setActiveView}
      />
      <main className="workspace" id="workspace">
        <WorkspaceHeader
          title={activeView === "settings" ? "Privacy & memory" : "Workspace"}
          connectionLabel={connectionLabel}
          connectionTone={connectionTone}
          apiVersion={apiVersion}
          isChecking={apiStatus === "checking"}
          onCheck={() => void checkApi()}
        />
        <div className="workspace-content">
          {!apiToken && desktopRuntime ? (
            <section className="desktop-startup-panel" role="status" aria-live="polite">
              <span className="eyebrow">DESKTOP RUNTIME</span>
              <h2>{desktopStartupState === "starting" ? "Starting your local assistant…" : "The local assistant could not start"}</h2>
              <p>
                {desktopStartupState === "starting"
                  ? "Akepson is launching its private Python API on a loopback-only port."
                  : desktopStartupError ?? "The backend process did not become ready."}
              </p>
              {desktopStartupState === "failed" && (
                <button className="primary-button" type="button" onClick={() => void startDesktop()}>
                  Retry startup
                </button>
              )}
            </section>
          ) : !apiToken ? (
            <ConnectionPanel
              apiStatus={apiStatus}
              token={tokenDraft}
              isConnecting={isConnecting}
              error={connectionError}
              onTokenChange={setTokenDraft}
              onSubmit={(formEvent) => void connect(formEvent)}
              onCheckApi={() => void checkApi()}
            />
          ) : activeView === "settings" ? (
            <SettingsPanel
              token={apiToken}
              generationActive={isSending}
              onUnauthorized={handleSettingsUnauthorized}
              onConversationsChanged={() => void refreshConversationListFromSettings()}
              onHistoryPurged={handleLocalHistoryPurged}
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
                {!desktopRuntime && (
                  <button className="secondary-button" type="button" onClick={forgetToken} disabled={isSending}>
                    Forget token
                  </button>
                )}
              </section>
              <ModelCatalogue
                models={models}
                isLoading={isRefreshingModels}
                error={modelError}
                onRefresh={() => void refreshModels()}
              />
              <div className="chat-layout">
                <ConversationSidebar
                  conversations={conversations}
                  selectedId={currentConversationId}
                  busy={isSending || isOpeningConversation}
                  onNew={startNewConversation}
                  onOpen={(id) => void openConversation(id)}
                  onRename={(conversation) => void renameConversationTitle(conversation)}
                  onExport={(conversation) => void exportOneConversation(conversation)}
                  onExportAll={() => void exportAllChatHistory()}
                  onDelete={(conversation) => void removeConversation(conversation)}
                />
                <ConversationView
                  messages={messages}
                  models={models}
                  selectedModel={selectedModel}
                  draft={draft}
                  busy={isSending || isOpeningConversation}
                  status={streamStatus}
                  error={streamError}
                  conversationTitle={currentConversation?.title ?? null}
                  conversationModel={conversationModel}
                  hasConversation={currentConversationId !== null}
                  onModelChange={setSelectedModel}
                  onDraftChange={setDraft}
                  onSubmit={(formEvent) => void sendMessage(formEvent)}
                  onCancel={cancelGeneration}
                />
              </div>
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
