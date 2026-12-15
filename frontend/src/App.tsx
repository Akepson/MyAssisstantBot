import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

import {
  ApiError,
  createConversation,
  deleteConversation,
  getConversation,
  getHealth,
  listConversations,
  listModels,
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
import { WorkspaceHeader } from "./components/WorkspaceHeader";

type ApiStatus = "checking" | "available" | "unavailable";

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
  const [apiStatus, setApiStatus] = useState<ApiStatus>("checking");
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

  useEffect(() => {
    const controller = new AbortController();
    void checkApi(controller.signal);
    return () => controller.abort();
  }, [checkApi]);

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
      <AppSidebar />
      <main className="workspace" id="workspace">
        <WorkspaceHeader
          connectionLabel={connectionLabel}
          connectionTone={connectionTone}
          apiVersion={apiVersion}
          isChecking={apiStatus === "checking"}
          onCheck={() => void checkApi()}
        />
        <div className="workspace-content">
          {!apiToken ? (
            <ConnectionPanel
              apiStatus={apiStatus}
              token={tokenDraft}
              isConnecting={isConnecting}
              error={connectionError}
              onTokenChange={setTokenDraft}
              onSubmit={(formEvent) => void connect(formEvent)}
              onCheckApi={() => void checkApi()}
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
                <button className="secondary-button" type="button" onClick={forgetToken} disabled={isSending}>
                  Forget token
                </button>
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
